"""Use worker-local Native worlds and shared, immutable weights for each update."""
import os
import sys
import json
import pickle
import subprocess
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic
sys.path.insert(0,str(Path(__file__).resolve().parent))
from round_train import (LIB,SEED,compile_row,batch_loss,corpus,model,random,
                         selected_batches,torch,validate_replay,world,WorldRequest,timed_eval)
import numpy as np


def bind(net,matrix):
    at=0
    for p in net.parameters():
        end=at+p.numel()
        p.data=matrix[at:end].view_as(p)
        at=end
    assert at==len(matrix)


def rl_group(net,job):
    from exploration_rloo import rollout
    from dataclasses import replace
    jobs=[replace(job,seed=job.seed+j) for j in range(8)]
    os.environ['CEM_STRICT_PREFIX_PAID']=str(len(job.prefix.open()['tape']) if job.prefix else 0)
    rows=rollout(net,jobs,version='frozen',native_library=LIB,event_mode='unified_query')
    rewards=[r['reward']['ticks'] for r in rows]
    avg=sum(rewards)/8
    groups={}
    for j,r in enumerate(rows):
        groups.setdefault(json.dumps(r['choices']),[]).append(j)
    plans=[];weights=[];expected=[]
    for ids in groups.values():
        j=ids[0];r=rows[j];cut=r['suffix_offset']
        checked=world(net,jobs[j],r['choices'][cut:])
        for k in ids:validate_replay(rows[k],checked)
        plans.append(compile_row(checked))
        advantage=sum((rewards[k]-avg)*8/7000 for k in ids)/32
        weights.append([advantage if i>=cut else 0. for i in range(len(r['lp']))])
        expected.append(r['lp'])
    if any(any(w) for w in weights):
        loss,lp=batch_loss(net,plans,weights,2.,'cpu')
        loss.backward()
    else:
        with torch.no_grad():_,lp=batch_loss(net,plans,weights,2.,'cpu')
    obs=torch.cat(expected);actual=lp.detach()
    torch.testing.assert_close(actual,obs,atol=2e-5,rtol=1e-5)
    return dict(ticks=sum(rewards),effective=sum(r['reward']['effective'] for r in rows),
                error=float((actual-obs).abs().max()),worlds=len(rows))


def worker(folder,lane):
    writer=sys.stdout.buffer
    sys.stdout=sys.stderr
    torch.set_num_threads(1)
    net=model(416,SEED);entries=corpus(net)
    flat=torch.from_numpy(np.memmap(folder/'weights.bin',dtype='float32',mode='r+'))
    grad=torch.from_numpy(np.memmap(folder/f'grad-{lane}.bin',dtype='float32',mode='r+'))
    bind(net,flat)
    while True:
        try:cmd,arg=pickle.load(sys.stdin.buffer)
        except EOFError:return
        try:
            net.zero_grad(set_to_none=True)
            if cmd=='ping':result={}
            elif cmd=='rl':
                idx,seed,restored=arg;src=entries[idx][0]
                job=WorldRequest(src.program,src.initial,seed,bake=True,trace_public=True,
                                 prefix=src.prefix if restored else None,behavior_temperature=2.)
                result=rl_group(net,job)
            elif cmd=='ce':
                weights=[];plans=[]
                for idx,n in arg:
                    _,_,plan,cut=entries[idx]
                    plans.append(plan)
                    weights.append([1/256 if cut<=j<cut+n else 0. for j in range(len(plan[4]))])
                loss,_=batch_loss(net,plans,weights,1.,'cpu')
                loss.backward()
                result={'actions':sum(n for _,n in arg)}
            else:raise ValueError(cmd)
            if cmd!='ping':
                at=0
                for p in net.parameters():
                    slot=grad[at:at+p.numel()]
                    if p.grad is None:slot.zero_()
                    else:slot.copy_(p.grad.detach().flatten())
                    at+=p.numel()
            response=True,result
        except Exception:
            response=False,traceback.format_exc()
        pickle.dump(response,writer);writer.flush()


def main(folder,rounds):
    folder.mkdir(exist_ok=True,parents=True)
    torch.set_num_threads(1)
    cpu=model(416,SEED);params=list(cpu.parameters());vec=torch.nn.utils.parameters_to_vector(params).detach()
    n=len(vec)
    shared=torch.from_numpy(np.memmap(folder/'weights.bin',dtype='float32',mode='w+',shape=(n,)))
    shared.copy_(vec);bind(cpu,shared)
    grads=[torch.from_numpy(np.memmap(folder/f'grad-{k}.bin',dtype='float32',mode='w+',shape=(n,))) for k in range(4)]
    opt=torch.optim.AdamW(params,lr=1e-5,weight_decay=0)
    ck=folder/'working.pt';prev=0
    if ck.exists():
        c=torch.load(ck,map_location='cpu',weights_only=False);prev=c['round']
        cpu.load_state_dict(c['model']);opt.load_state_dict(c['optimizer'])
    entries=corpus(cpu);ids={id(e):i for i,e in enumerate(entries)}
    children=[subprocess.Popen([str(Path(__file__).with_name('run')),__file__,'worker',str(folder),str(k)],
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE) for k in range(4)]
    def rpc(child,msg):
        pickle.dump(msg,child.stdin);child.stdin.flush()
        ok,res=pickle.load(child.stdout)
        if not ok:raise RuntimeError(res)
        return res
    with ThreadPoolExecutor(4) as pool:
        def send(cmd,args):return list(pool.map(rpc,children,[(cmd,arg) for arg in args]))
        def update():
            combined=grads[0]+grads[1];combined.add_(grads[2]).add_(grads[3])
            length=combined.norm()
            if not torch.isfinite(length):raise ValueError('Nonfinite gradient')
            if length==0:return 0
            combined.mul_((1/(length+1e-6)).clamp(max=1))
            at=0
            for p in params:
                p.grad=combined[at:at+p.numel()].view_as(p);at+=p.numel()
            opt.step()
            return 1
        try:
            send('ping',[0]*4)
            for number in range(prev+1,rounds+1):
                t=monotonic()
                before=timed_eval(cpu);t1=monotonic()
                count=0
                for batch in selected_batches(entries,random.Random(SEED+number)):
                    parts=[[(ids[id(e)],n) for e,n in batch[k::4]] for k in range(4)]
                    count+=sum(r['actions'] for r in send('ce',parts));update()
                assert count==4096
                t2=monotonic();ce=timed_eval(cpu);t3=monotonic()
                err=0.;rlupdates=0;ticks=0;eff=0;worlds=0
                for step in range(32):
                    rng=random.Random(SEED*1000000+number*128+step)
                    args=[(rng.randrange(len(entries)),SEED*100000+number*1024+step*32+k*8,bool(k%2)) for k in range(4)]
                    rr=send('rl',args);rlupdates+=update()
                    for r in rr:
                        err=max(err,r['error']);ticks+=r['ticks'];eff+=r['effective'];worlds+=r['worlds']
                assert worlds==1024
                t4=monotonic();after=timed_eval(cpu);t5=monotonic()
                data=dict(round=number,params=n,seed=SEED,seconds=t5-t,clock=dict(before_eval=t1-t,ce=t2-t1,
                          ce_eval=t3-t2,rl=t4-t3,rl_eval=t5-t4),ce_actions=count,rl_worlds=worlds,
                          rl_updates=rlupdates,training_ticks=ticks,training_effective=eff,logp_error=err,
                          before=before,after_ce=ce,after_rl=after)
                dest=folder/f'round-{number:02d}.json';dest.write_text(json.dumps(data))
                tmp=ck.with_suffix('.partial')
                torch.save(dict(round=number,model=cpu.state_dict(),optimizer=opt.state_dict()),tmp)
                tmp.replace(ck)
                os.link(ck,folder/f'working-{number:02d}.pt')
                print(number,round(t5-t,3),data['clock'],sum(w['regions'] for w in after['worlds']),flush=True)
        finally:
            for c in children:c.stdin.close()
            for c in children:c.wait()


if __name__=='__main__':
    if sys.argv[1]=='worker':worker(Path(sys.argv[2]),int(sys.argv[3]))
    else:main(Path(sys.argv[1]),int(sys.argv[2]))

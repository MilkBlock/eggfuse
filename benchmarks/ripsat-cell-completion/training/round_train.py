"""Fresh Track B training with terminal FCD CE and eight-sibling Native RLOO."""
import argparse
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import sys
from time import monotonic

import torch
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(1,str(Path(__file__).resolve().parents[1]))
from journal import compile_row, batch_loss
from snapshot_student_trial import evaluate
from exploration_rloo import NativePrefix,LiveBake,WorldRequest,base_catalog,episode,open_world,rollout
from frontier_width_foundation import model
from end_native_completion import actions
from end_closure import graph
from exploration_nodes import key

ROOT=Path('/Volumes/CEMWidthDec09/scaling-dec10')
LIB=Path('/tmp/cem-prefix-snapshot-target/release/libcem_cohort_native.dylib')
SEED=71
DEVICE='mps'


def world(net,job,choices,*,grad=False):
    os.environ['CEM_STRICT_PREFIX_PAID']=str(len(job.prefix.open()['tape']) if job.prefix else 0)
    def fresh():
        return open_world(job.program,binary=LIB)
    with fresh() as env:
        return episode(net,env,{'x':job.initial},base_catalog(job.program),1,job.seed,
                       choices=choices,prefix=job.prefix,bake=LiveBake(lambda:json.loads(job.program.read_bytes()),fresh),
                       event_mode='unified_query',teacher_prefill=grad,retain=grad,evidence_only=not grad,
                       behavior_temperature=job.behavior_temperature,trace_public=True)


def prefix_jobs():
    for raw in map(json.loads,gzip.open(ROOT/'current-snapshot/full-terminal.jsonl.gz')):
        if not raw['full']:continue
        st=json.loads(gzip.decompress((ROOT/'fcd-v2/states'/raw['state']).read_bytes()))
        pref=NativePrefix(**st['prefix']);p=pref.open()
        job=WorldRequest(Path(raw['program']),p['initial'],st['source']['seed'],bake=True,prefix=pref,trace_public=True)
        yield job


def corpus(net):
    entries=[]
    for raw in map(json.loads,gzip.open(ROOT/'current-snapshot/full-terminal.jsonl.gz')):
        if not raw['full']:continue
        st=json.loads(gzip.decompress((ROOT/'fcd-v2/states'/raw['state']).read_bytes()))
        pref=NativePrefix(**st['prefix']);p=pref.open()
        job=WorldRequest(Path(raw['program']),p['initial'],st['source']['seed'],bake=True,prefix=pref,trace_public=True)
        suffix=actions(raw['suffix'])
        r=world(net,job,suffix)
        assert r['reward']==raw['after_reward'] and key(graph(r['receipt']['final']))==raw['reference_hash']
        assert r['tape'][r['public_decisions'][r['suffix_offset']]['paid']:]==raw['signed']
        entries.append((job,suffix,compile_row(r),len(p['choices'])))
    return entries


def timed_eval(net):
    os.environ['CEM_STRICT_PREFIX_PAID']='0'
    return evaluate(net.cpu().eval(),LIB,32)


def selected_batches(entries,rng):
    for _ in range(16):
        left=256;batch=[]
        while left:
            entry=rng.choice(entries)
            n=min(left,len(entry[1]))
            batch.append((entry,n));left-=n
        yield batch


def validate_replay(observed,checked):
    for field in ('choices','reward','registrations','tape','pubs','public_decisions'):
        if checked[field]!=observed[field]: raise ValueError('replay drift: '+field)
    for field in ('credit','layout','counts','final'):
        if checked['receipt'][field]!=observed['receipt'][field]: raise ValueError('Native drift: '+field)


def sample_groups(net,entries,number,step):
    rng=random.Random(SEED*1000000+number*128+step)
    jobs=[];result=[]
    for g in range(4):
        src=rng.choice(entries)[0]
        pref=src.prefix if g%2 else None
        seed=SEED*100000+number*1024+step*32+g*8
        jobs.extend(WorldRequest(src.program,src.initial,seed+j,bake=True,prefix=pref,
                                 behavior_temperature=2.,trace_public=True) for j in range(8))
    buckets={}
    for i,j in enumerate(jobs):
        cutoff=len(j.prefix.open()['tape']) if j.prefix else 0
        buckets.setdefault(cutoff,[]).append(i)
    result=[None]*len(jobs)
    for cutoff,ii in buckets.items():
        os.environ['CEM_STRICT_PREFIX_PAID']=str(cutoff)
        part=rollout(net,[jobs[i] for i in ii],version=f'{number}-{step}',native_library=LIB,event_mode='unified_query')
        for i,row in zip(ii,part,strict=True):result[i]=row
    return jobs,result


def cpu_sync(cpu,learner):
    cpu.load_state_dict(learner.state_dict())


def train_round(cpu,learner,opt,entries,number,mode,eval_before=None):
    rng=random.Random(SEED+number)
    baseline=mode=='reference'
    wall=monotonic(); clock={}
    before=timed_eval(cpu) if eval_before is None else eval_before
    clock['before_eval']=monotonic()-wall
    t=monotonic(); count=0
    for batch in selected_batches(entries,rng):
        opt.zero_grad(set_to_none=True)
        if baseline:
            for (job,suffix,_,cut),n in batch:
                r=world(cpu,job,suffix,grad=True)
                (-r['lp'][cut:cut+n].sum()/256).backward()
        else:
            for i in range(0,len(batch),8):
                group=batch[i:i+8];weights=[];plans=[]
                for (_,_,plan,cut),n in group:
                    plans.append(plan);weights.append([1/256 if cut<=j<cut+n else 0. for j in range(len(plan[4]))])
                loss,_=batch_loss(learner,plans,weights,1.,DEVICE);loss.backward()
        torch.nn.utils.clip_grad_norm_(learner.parameters(),1.,error_if_nonfinite=True);opt.step()
        count+=sum(n for _,n in batch)
    assert count==4096
    if not baseline:cpu_sync(cpu,learner)
    clock['ce']=monotonic()-t;t=monotonic()
    ce=timed_eval(cpu);clock['ce_eval']=monotonic()-t
    clock.update(rollout=0.,backward_verify=0.)
    error=0.;ticks=0; updates=0; effective=0
    for step in range(32):
        t=monotonic()
        jobs,rows=sample_groups(cpu,entries,number,step)
        clock['rollout']+=monotonic()-t;t=monotonic()
        opt.zero_grad(set_to_none=True)
        for g in range(4):
            group=rows[8*g:8*g+8];rewards=[r['reward']['ticks'] for r in group]
            ticks+=sum(rewards);effective+=sum(r['reward']['effective'] for r in group)
            avg=sum(rewards)/8
            unique={}
            for j,r in enumerate(group):
                ident=json.dumps(r['choices']);unique.setdefault(ident,[]).append(j)
            plans=[];weights=[];expected=[]
            for ids in unique.values():
                j=ids[0];r=group[j];job=jobs[8*g+j];cut=r['suffix_offset']
                advantage=sum((rewards[k]-avg)*8/7000 for k in ids)/32
                if baseline:
                    with torch.set_grad_enabled(bool(advantage)):
                        checked=world(cpu,job,r['choices'][cut:],grad=True)
                else:checked=world(cpu,job,r['choices'][cut:])
                for k in ids:validate_replay(group[k],checked)
                if baseline:
                    torch.testing.assert_close(checked['lp'],r['lp'],atol=2e-5,rtol=1e-5)
                    if advantage:(-advantage*checked['lp'][cut:].sum()).backward()
                else:
                    plans.append(compile_row(checked))
                    weights.append([advantage if i>=cut else 0. for i in range(len(r['lp']))])
                    expected.append(r['lp'])
            if not baseline:
                loss,lp=batch_loss(learner,plans,weights,2.,DEVICE)
                obs=torch.cat(expected);actual=lp.detach().cpu()
                # Archived historical prefix logp is not used in the on-policy loss.
                torch.testing.assert_close(actual,obs,atol=2e-5,rtol=1e-5)
                error=max(error,float((actual-obs).abs().max()))
                if any(any(w) for w in weights):loss.backward()
        if torch.nn.utils.clip_grad_norm_(learner.parameters(),1.,error_if_nonfinite=True)>0:
            opt.step();updates+=1
        if not baseline:cpu_sync(cpu,learner)
        clock['backward_verify']+=monotonic()-t
    t=monotonic();after=timed_eval(cpu);clock['rl_eval']=monotonic()-t
    return dict(round=number,seconds=monotonic()-wall,clock=clock,ce_actions=count,rl_worlds=1024,
                rl_updates=updates,training_ticks=ticks,training_effective=effective,logp_error=error,
                before=before,after_ce=ce,after_rl=after)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['reference','fast'])
    p.add_argument('folder',type=Path)
    p.add_argument('--rounds',type=int,default=16)
    a=p.parse_args();a.folder.mkdir(exist_ok=True,parents=True)
    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    cpu=model(416,SEED);n=sum(p.numel() for p in cpu.parameters())
    init=hashlib.sha256(b''.join(p.detach().numpy().tobytes() for p in cpu.parameters())).hexdigest()
    t=monotonic();entries=corpus(cpu);prep=monotonic()-t
    print('prepared',len(entries),'parameters',n,'seconds',prep,flush=True)
    learner=copy.deepcopy(cpu).to(DEVICE) if a.mode=='fast' else cpu
    opt=torch.optim.AdamW(learner.parameters(),lr=1e-5,weight_decay=0.)
    ck=a.folder/'working.pt';prev=0
    if ck.exists():
        blob=torch.load(ck,map_location='cpu',weights_only=False);prev=blob['round']
        learner.load_state_dict(blob['model']);opt.load_state_dict(blob['optimizer']);cpu_sync(cpu,learner)
    for number in range(prev+1,a.rounds+1):
        data=train_round(cpu,learner,opt,entries,number,a.mode)
        data.update(initial_sha=init,seed=SEED,params=n,preparation_s=prep)
        dest=a.folder/f'round-{number:02d}.json';dest.write_text(json.dumps(data))
        temp=ck.with_suffix('.partial')
        torch.save(dict(model=cpu.state_dict(),optimizer=opt.state_dict(),round=number),temp)
        temp.replace(ck)
        print(number,data['seconds'],data['clock'],sum(w['regions'] for w in data['after_rl']['worlds']),flush=True)

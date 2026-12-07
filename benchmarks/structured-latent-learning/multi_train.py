"""Identical complete trajectories and alternative logits; vary only the supervised decision loss."""
import gzip
import json
from pathlib import Path
import random
import sys
import time

import massive_train as m


def train(root,mode):
    m.storage_check()
    torch=m.torch;torch.set_num_threads(1)
    source='conditional-multi.jsonl.gz' if mode=='conditional' else 'multi-training.jsonl.gz'
    rows=list(map(json.loads,gzip.open(root/source,'rt')))
    random.Random(6116).shuffle(rows)
    model=m.ld.DeltaModel(m.donor()[0]).eval()
    ck=torch.load(m.CK,weights_only=False);model.load_state_dict(ck['model'])
    opt=torch.optim.Adam(model.parameters());opt.load_state_dict(ck['adam'])
    torch.set_rng_state(ck['rng'])
    for g in opt.param_groups:g['lr']=3e-5
    out=root/('multi-'+mode);out.mkdir(exist_ok=False)
    rid=m.api('runs/create',dict(experiment_id='16',run_name='Graph multi CE '+mode,start_time=int(time.time()*1000)))['run']['info']['run_id']
    (out/'run-id').write_text(rid)
    _,held=m.pool()
    tasks=[(x,939010+i*8+j) for i,x in enumerate(held) for j in range(2)]
    def evaluate(step):
        res=m.collect(model,tasks,'dev')
        metrics=dict(dev_effective=sum(r['reward']['effective'] for r in res),dev_ticks=sum(r['reward']['ticks'] for r in res),dev_cases=len(res))
        (out/f'dev-{step}.json').write_text(json.dumps(metrics))
        log(metrics)
    def log(values):
        m.api('runs/log-batch',dict(run_id=rid,metrics=[dict(key=k,value=v,step=cells,timestamp=int(time.time()*1000)) for k,v in values.items()]))
    cells=actions=0;evaluate(0);start=time.monotonic()
    with (out/'curve.jsonl').open('w') as ledger:
        for step in range(1,65):
            opt.zero_grad(set_to_none=True)
            total=objective=ce=0
            for j in range(8):
                row=rows[((step-1)*8+j)%len(rows)]
                p=row['plan'];k=row['pos'];domain,original=p['labels'][k]
                alts=[]
                for target in row['targets']:
                    labels=p['labels'].copy();labels[k]=(domain,target)
                    plan=dict(p,labels=labels)
                    if 'event_dependencies' not in plan:
                        from latent_delta_compile import event_dependencies
                        plan['event_dependencies']=event_dependencies(p)
                    alts.append(plan)
                values=m.scores(model,alts)
                observed=values[row['targets'].index(original)]
                candidate=torch.stack([v[k] for v in values])
                real=candidate[row['targets'].index(original)]
                if mode=='set':
                    selected=candidate.logsumexp(0)
                elif mode in ('weighted','conditional'):
                    rewards=candidate.new_tensor([row['returns'][str(t)] for t in row['targets']])
                    selected=(candidate+(rewards-rewards.max())/1000).logsumexp(0)
                else:
                    selected=real
                objective-=observed.sum()-real+selected
                ce-=observed.detach().sum().item()
                total+=len(observed);cells+=p['cells']
            value=objective/total;value.backward()
            grad=float(torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True));opt.step()
            actions+=total
            metrics=dict(step=step,cells=cells,supervised=actions,train_ce=ce/total,objective=value.item(),grad=grad,elapsed=time.monotonic()-start)
            ledger.write(json.dumps(metrics)+'\n');ledger.flush();log(metrics)
            if step in (16,32,64):
                tmp=out/'next.pt';torch.save(dict(model=model.state_dict(),adam=opt.state_dict(),rng=torch.get_rng_state(),
                   cursor=step*8,step=step,seed=6116,mode=mode,cells=cells),tmp);tmp.replace(out/f'step-{step}.pt');evaluate(step)
    m.api('runs/update',dict(run_id=rid,status='FINISHED',end_time=int(time.time()*1000)))


if __name__=='__main__':train(Path(sys.argv[1]),sys.argv[2])

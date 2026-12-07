"""Branch following real productive publications. Resolve control and every REF through Native replay."""
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import sys
from concurrent.futures import ThreadPoolExecutor
import massive_train as m


def digest(obj):
    return hashlib.sha256(m.ld.canonical(obj).encode()).hexdigest()


def final_key(receipt):
    return digest(sorted(m.ld.canonical(row) for row in receipt['final']))


def fused_training(train):
    # Combine disjoint object backgrounds from the same compiled program.
    from collections import defaultdict
    by_program=defaultdict(list)
    for x in train:
        by_program[str(m.location(x))].append(x)
    result=[]
    for group in by_program.values():
        for a,b,c in zip(group[::3],group[1::3],group[2::3]):
            def names(x):
                return {v['eq'] for row in x['x'] for v in row['values'] if 'eq' in v}
            if names(a)&names(b) or names(b)&names(c) or names(c)&names(a):
                continue
            result.append(dict(foundation=a['foundation'],family=a['family'],x=a['x']+b['x']+c['x']))
    return result


def main(out, fused, checkpoint=None):
    m.storage_check()
    m.torch.set_num_threads(1)
    net = m.ld.DeltaModel(m.donor()[0]).eval()
    checkpoint=checkpoint or m.CK
    state=m.torch.load(checkpoint,weights_only=False)
    net.load_state_dict(state['model'])
    train,_=m.pool()
    states=fused_training(train) if fused else train[:64]
    tasks=[(x,730000+i*8+j) for i,x in enumerate(states) for j in range(8)]
    accepted={}
    parents={}
    accounts=dict(proposals=len(tasks),forks=0,productive_suffixes=0,replay=0,paid=0)
    with m.torch.no_grad(), gzip.open(out/'expansion.jsonl.gz','wt') as ledger:
        for start in range(0,len(tasks),32):
            base=m.collect(net,tasks[start:start+32],'graph-expansion')
            for (x,seed),r in zip(tasks[start:start+32],base):
                accounts['paid']+=r['reward']['paid']
                good={tok for tok,count in r['receipt']['credit']['origins'] if count>0}
                for run in sorted({q['run'] for q in r['tape'] if q['token'] in good}):
                    cut=next((i for i,n in enumerate(r['decision_runs']) if n>run),None)
                    if cut is None:continue
                    prefix=r['choices'][:cut]
                    identity=digest([str(m.location(x)),x['x'],prefix,r['frames'][:1+list(f['run'] for f in r['frames']).index(r['decision_runs'][cut])]])
                    if identity in parents:continue
                    parents[identity]=True
                    p=m.location(x);cat=m.base_catalog(p)
                    def roll(arg):
                        seed2,choices=arg
                        with m.torch.no_grad(),m.open_world(p,binary=m.LIB) as env:
                            return m.episode(net,env,x,cat,1,seed2,choices=choices,retain=False,event_mode='unified_query',record_page=True)
                    with ThreadPoolExecutor(4) as pool:
                        children=list(pool.map(roll,[(seed*13+j,itertools.chain(prefix,itertools.repeat(None))) for j in range(8)]))
                    for child in children:
                        accounts['forks']+=1;accounts['paid']+=child['reward']['paid']
                        first=r['decision_runs'][cut]
                        assert child['choices'][:cut]==prefix and [f for f in child['frames'] if f['run']<=first]==[f for f in r['frames'] if f['run']<=first]
                        assert [q for q in child['tape'] if q['run']<first]==[q for q in r['tape'] if q['run']<first]
                        assert m.torch.allclose(child['lp'][:cut],r['lp'][:cut],atol=3e-5,rtol=0)
                        credit=dict(child['receipt']['credit']['origins'])
                        suffix=sum(credit.get(q['token'],0) for q in child['tape'] if q['run']>=first)
                        if not suffix:continue
                        accounts['productive_suffixes']+=1
                        graph=final_key(child['receipt'])
                        dedup=(identity,m.ld.canonical(child['choices'][cut:] if fused else child['choices'][cut]),graph)
                        if dedup in accepted:continue
                        replay=roll((0,child['choices']))
                        accounts['paid']+=replay['reward']['paid'];accounts['replay']+=1
                        assert replay['tape']==child['tape'] and final_key(replay['receipt'])==graph and replay['reward']==child['reward']
                        assert all(replay['receipt'][key]==child['receipt'][key] for key in ('counts','credit','layout','unused'))
                        plan=m.plan_for(replay,cat)
                        accepted[dedup]=True
                        ledger.write(json.dumps(dict(state=identity,x=x,cut=cut,run=first,graph=graph,choices=child['choices'],frames=replay['frames'],
                                     tape=replay['tape'],receipt=replay['receipt'],plan=plan,decision_runs=replay['decision_runs'],suffix=suffix,
                                     reward=replay['reward'],prefix_seed=seed))+'\n')
    accounts.update(unique_states=len(parents),retained=len(accepted),donor=str(checkpoint),donor_sha256=hashlib.sha256(checkpoint.read_bytes()).hexdigest())
    (out/'expansion-account.json').write_text(json.dumps(accounts,indent=2))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--fused',action='store_true')
    parser.add_argument('--checkpoint',type=Path)
    args=parser.parse_args()
    main(args.out,args.fused,args.checkpoint)

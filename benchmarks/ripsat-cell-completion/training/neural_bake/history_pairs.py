"""Pair old and DAG compilation at the same first committed selection."""
import json
import os
import random
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import round_train as t
from cem_v11.abi import invocation_claims

def recover(seed, jobs):
    rd,offset=divmod(seed-7100000,1024)
    step,k=divmod(offset,32)
    rng=random.Random(71000000+rd*128+step)
    for _ in range(k//8+1):
        source=jobs[rng.randrange(len(jobs))]
    return replace(source,seed=seed,behavior_temperature=2.,prefix=source.prefix if k//8%2 else None)

def first_commit(choices):
    for i,(k,_) in enumerate(choices):
        if k=='commit':
            return choices[:i+1]+[('end',0)]
    return None

def compare(net, job, prefix, arm):
    os.environ['CEM_COMPOSE_ARM']=arm
    r=t.world(net,job,prefix)
    cert=r['certificates'][-1]
    assert cert['stop']=='commit'
    result={k:v for k,v in cert.items() if k!='pointer'}
    if 'scope' in cert:
        result['regs']=r['registrations']
        result['tape']=r['tape']
        result['credit']=r['receipt']['credit']
    return result

if __name__=='__main__':
    os.environ.update(CEM_ROOT_CREDIT='1',CEM_BAKE_MEMBERS='dynamic')
    base=Path(sys.argv[1])
    output=Path(sys.argv[2])
    jobs=list(t.prefix_jobs())
    net=t.model(208,71)
    for width in (416,848):
        counts=Counter()
        with (output/f'history-{width}.jsonl').open('w') as stream:
            for f in sorted((base/f'checkpoints/w{width}-s71-dynamic-fcd1').glob('train-*.jsonl')):
                for row in map(json.loads,f.open()):
                    if row['seed']>=7117408 or not row['picks']:continue
                    prefix=first_commit(t.actions(row['choices']))
                    if not prefix:continue
                    job=recover(row['seed'],jobs)
                    assert str(job.program)==row['program'] and bool(job.prefix)==row['restored']
                    try:
                        old=compare(net,job,prefix,'A')
                        dag=compare(net,job,prefix,'B')
                        assert old['members']==dag['members']
                        counts[old.get('rejection','ok'),dag.get('rejection','ok')]+=1
                        print(json.dumps(dict(seed=job.seed,prefix=prefix,old=old,dag=dag)),file=stream)
                    except ValueError as exc:
                        counts['unreplayed',str(exc)[:90]]+=1
        print(width,counts,flush=True)

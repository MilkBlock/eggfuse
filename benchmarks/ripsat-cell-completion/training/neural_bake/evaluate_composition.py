"""Cold-start policy panels. Reference closures are evaluated only after each rollout."""
import json
import os
import sys
import time
import gzip
from pathlib import Path
from collections import Counter

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import round_train as t
import snapshot_student_trial as trial
from cem_v11.abi import rooted_reward

folder=Path(sys.argv[1])
width,arm=folder.name.split('-')[:2]
rd=int(sys.argv[3]) if len(sys.argv)>3 else 16
os.environ.update(CEM_ROOT_CREDIT='1',CEM_BAKE_MEMBERS='dynamic',CEM_STRICT_PREFIX_PAID='0',CEM_COMPOSE_ARM=arm)
net=t.model(int(width[1:]),71)
net.load_state_dict(t.torch.load(folder/f'working-{rd:02d}.pt',weights_only=False,map_location='cpu')['model'])
original=trial.rollout
reference=trial.with_reference_closures

def measured(net,jobs,**kwargs):
    start=time.perf_counter()
    rows=original(net,jobs,**kwargs)
    times.append(time.perf_counter()-start)
    for job,row in zip(jobs,rows):
        regs=row['registrations']
        tape=row['tape']
        counts=Counter(k for k,v in row['choices'])
        calls=[(i,q) for i,q in enumerate(tape) if 'graph' in q]
        positive=0
        if calls:
            with t.open_world(job.program,binary=t.LIB) as env:
                for layout,at,_ in regs:
                    env=env.registered(layout,at)
                receipt,frames=env(job.initial,tape,[r[0] for r in regs],report_layout_origins=True)
            for key in ('final','credit'):
                assert receipt[key]==row['receipt'][key]
            for i,q in calls:
                scores=[rooted_reward(tape,receipt,frames,0,cut)['effective'] for cut in (i,i+1)]
                positive+=int(scores[0]>scores[1])
        certs=[{k:v for k,v in cert.items() if k!='pointer'} for cert in row['certificates'] if 'members' in cert]
        evidence.append(dict(seed=job.seed,program=str(job.program),initial=job.initial,tape=tape,
            decisions=len(row['choices']),actions=row['choices'],reward=row['reward'],native=row['receipt'],
            registrations=regs,calls=len(calls),positive=positive,certs=certs,attempts=counts['compose']+counts['begin'],
            domains=sum(len(d['domain']) for d in row['public_decisions']),costs=row['costs']))
    return rows

def closure(path,jobs,rows):
    triples=list(reference(path,jobs,rows))
    for job,row,ref in triples:
        initial=trial.semantic_nodes(job.initial)
        target=trial.semantic_nodes(ref['final'])-initial
        actual=trial.semantic_nodes(row['receipt']['final'])-initial
        final=t.key(t.graph(row['receipt']['final']))
        expected=t.key(t.graph(ref['final']))
        hashes[str(path),job.seed]=dict(final=final,exact=int(final==expected),coverage=len(target & actual)/len(target) if target else 1)
    return triples

trial.rollout=measured
trial.with_reference_closures=closure
for panel,seed in [('original',None),('independent',9310)]:
    if seed:
        trial.bench.ROOT=Path(sys.argv[2])/'configurations/held-programs'
        trial.bench.PROGRAMS=(('(Ln x)','(Mul x x)','(Sin x)'),('(Cos x)','(Add x x)','(Div x x)','(Sin x)'),('(Pow x y)','(Add y x)','(Div x y)'),('(Div x y)','(Mul y x)','(Pow y x)','(Add x y)'))
    evidence=[]
    hashes={}
    times=[]
    started=time.perf_counter()
    result=t.evaluate(net,t.LIB,32,**({'first_seed':seed} if seed else {}))['worlds']
    elapsed=time.perf_counter()-started
    if not seed and not os.environ.get('CEM_TYPED_INPUTS'):
        assert result==json.loads((folder/f'round-{rd:02d}.json').read_bytes())['after_rl']['worlds']
    assert len(result)==len(evidence)==128
    for row in evidence:
        row.update(hashes[row['program'],row['seed']])
    suffix={'1':'-typed','ref':'-ref','recipe':'-recipe',None:''}[os.environ.get('CEM_TYPED_INPUTS')]
    with gzip.open(folder/f'{panel}-{rd}{suffix}.json.gz','wt') as stream:
        json.dump(dict(worlds=result,receipts=evidence,rollout_s=sum(times),audit_s=elapsed),stream)
    print(folder.name,panel,sum(w['regions'] for w in result),sum(e['positive'] for e in evidence),flush=True)

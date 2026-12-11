"""Offline intervention only. Try one-versioned-argument substitutions after registration."""
import json
import os
import sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
from history_pairs import t,recover
from cem_v11.abi import rooted_reward

def variants(public,refs):
    rows={}
    for event in public:
        for kind,_,item in (r for r in event if r[0] in ('updates','retired')):
            if kind=='updates':
                addr,row=item
                rows[addr['token'],addr['op']]=(row['version'],row['table'])
            else:
                rows.pop((item['token'],item['op']),None)
    for i,(owner,op,version) in enumerate(refs):
        if (owner,op) not in rows or rows[owner,op][0]!=version:
            continue
        for a,(v,table) in rows.items():
            if table==rows[owner,op][1] and a!=(owner,op):
                yield refs[:i]+[(*a,v)]+refs[i+1:]

os.environ.update(CEM_BAKE_MEMBERS='dynamic',CEM_ROOT_CREDIT='1',CEM_COMPOSE_ARM='B')
net=t.model(208,71)
jobs=list(t.prefix_jobs())
base=Path(sys.argv[1])
for width in [416,848]:
    counters=Counter()
    with (base/f'rebind-{width}.jsonl').open('w') as output:
        for example in map(json.loads,(base/f'history-{width}.jsonl').open()):
            dag=example['dag']
            if 'scope' not in dag or 'scope' in example['old']:continue
            job=recover(example['seed'],jobs)
            prefix=t.actions(example['prefix'])
            r=t.world(net,job,prefix)
            refs=dag['scope']['refs']
            rid=len(t.base_catalog(job.program).entries)+len(r['registrations'])-1
            attempts=[]
            status='no alternative'
            for binding in variants(r['pubs'],refs):
                choices=prefix[:-1]+[('recipe',rid)]+[('port',tuple(ref)) for ref in binding]
                def choose(labels,*args):
                    if choices:return choices.pop(0)
                    return ('end',0)
                trial=t.world(net,job,choose)
                q=trial['tape'][-1]
                assert 'graph' in q
                with t.open_world(job.program,binary=t.LIB) as env:
                    for layout,at,_ in trial['registrations']:
                        env=env.registered(layout,at)
                    rc,frames=env(job.initial,trial['tape'],[reg[0] for reg in trial['registrations']],report_layout_origins=True)
                assert rc['final']==trial['receipt']['final'] and rc['credit']==trial['receipt']['credit']
                success=rc['layout']['counts']['completed_layouts'].get(str(q['graph']['layout']),0)>0
                effective=rooted_reward(trial['tape'],rc,frames,0,len(trial['tape'])-1)['effective']
                attempts.append([binding,success,effective])
                if success:
                    status='positive' if effective else 'completed'
                    if effective:break
                elif status=='no alternative':status='rejected or incomplete'
            counters[status]+=1
            print(json.dumps(dict(seed=job.seed,status=status,attempts=attempts,receipt=rc if attempts else None)),file=output)
    print(width,counters,flush=True)

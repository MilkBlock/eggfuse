"""Replay 147 shortfalls. Try compressing the final two same-page requests using earlier applies."""
import gzip
import json
import os
import sys
from collections import Counter
from itertools import permutations
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import round_train as t

net=t.model(208,71)
stats=Counter()
out=Path(sys.argv[1])
os.environ.update(CEM_BAKE_MEMBERS='scope',CEM_ROOT_CREDIT='1')
with gzip.open(out/'frontiers.jsonl.gz','wt') as stream:
    for raw in map(json.loads,gzip.open(t.ROOT/'current-snapshot/full-terminal.jsonl.gz')):
        if raw['full']:
            continue
        st=json.loads(gzip.decompress((t.ROOT/'fcd-v2/states'/raw['state']).read_bytes()))
        prefix=t.NativePrefix(**st['prefix'])
        job=t.WorldRequest(Path(raw['program']),prefix.open()['initial'],st['source']['seed'],bake=True,prefix=prefix,trace_public=True)
        os.environ['CEM_BAKE_MEMBERS']='scope'
        os.environ.pop('CEM_ROOT_CREDIT',None)
        baseline=t.world(net,job,t.actions(raw['suffix']))
        assert t.key(t.graph(baseline['receipt']['final']))==raw['actual_hash']
        assert baseline['reward']==raw['after_reward']
        os.environ['CEM_ROOT_CREDIT']='1'
        baseline=t.world(net,job,t.actions(raw['suffix']))
        doc=dict(state=raw['state'],remaining=raw['reference_rows']-raw['actual_rows'],tested=0,status='not a same-page pair')
        a,b=raw['signed'][-2:] if len(raw['signed'])>=2 else (None,None)
        if a and a['run']==b['run'] and 'graph' not in a and 'graph' not in b:
            doc['status']='no earlier matching shape'
            earlier=[q for q in baseline['tape'] if q['run']<a['run'] and 'graph' not in q]
            os.environ.update(CEM_BAKE_MEMBERS='dynamic',CEM_COMPOSE_ARM='C')
            suffix=[d['chosen'] for d in baseline['public_decisions'][baseline['suffix_offset']:] if d['paid']<a['token']-1 and all(k!='bake' for k,_ in d['domain'])]
            for u,v in permutations(earlier,2):
                if u['run']!=v['run'] or u['token']>v['token'] or (u['rule'],v['rule'])!=(a['rule'],b['rule']):
                    continue
                seq=suffix+[('compose',0),('cell',u['token']),('cell',v['token']),('commit',0)]
                seq+=[('recipe',len(t.base_catalog(job.program).entries)+len(baseline['registrations']))]
                seq+=[('port',(p['address']['token'],p['address']['op'],p['version'])) for p in a['parents']+b['parents']]
                doc['tested']+=1
                def choose(labels,*args):
                    if not seq:return ('end',0)
                    return seq.pop(0)
                try:
                    row=t.world(net,job,choose)
                except ValueError as error:
                    doc['status']='unavailable action'
                    doc['failure']=str(error)[:160]
                    continue
                doc['status']='different result'
                if row['receipt']['final']==baseline['receipt']['final'] and row['reward']['effective']==baseline['reward']['effective'] and row['reward']['paid']<baseline['reward']['paid']:
                    doc.update(status='same final lower paid',tape=row['tape'],receipt=row['receipt'],reward=row['reward'])
                    break
        stats[doc['status']]+=1
        print(json.dumps(doc),file=stream)
print(stats)

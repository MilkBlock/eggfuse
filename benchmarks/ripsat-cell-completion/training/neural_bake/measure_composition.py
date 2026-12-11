"""Audit newly registered templates and attribute fresh calls via signed Native origins."""
import gzip
import json
import os
import sys
from collections import Counter,defaultdict
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from history_pairs import recover,t
from cem_v11.abi import invocation_claims,rooted_reward

base=Path(sys.argv[1])
jobs=list(t.prefix_jobs())
os.environ['CEM_ROOT_CREDIT']='1'
for folder in sorted(base.glob('w*-*')):
    if not folder.is_dir() or not (folder/'working-16.pt').exists() or ((folder/'learning.json').exists() and 'version' in json.loads((folder/'learning.json').read_bytes())):
        continue
    totals=defaultdict(Counter)
    layouts=set()
    reasons=Counter()
    cases=[]
    seen=set()
    for path in folder.glob('train-*.jsonl'):
        for row in map(json.loads,path.open()):
            seed=row['seed']
            if seed in seen:
                raise ValueError(('duplicate training row',seed))
            seen.add(seed)
            rd=(seed-7100000)//1024
            c=totals[rd]
            c.update(worlds=1,attempts=row['picks'],registrations=len(row['new']),calls=len(row['calls']),
                     decisions=row['decisions'],commits=sum(k=='commit' for k,_ in row['choices']),
                     cancels=sum(k=='cancel' for k,_ in row['choices']),effective=row['effective'],
                     member_picks=sum(k=='cell' for k,_ in row['choices']))
            certs={}
            # Archived prefix certificates can include old-scope failures.
            selections=[c for c in row['certs'] if 'stop' in c]
            assert len(selections)==row['picks']
            for cert in selections:
                c['compiler_s']+=cert.get('compile_s',0.)
                if cert.get('rejection'):
                    reasons[cert['rejection']]+=1
                if 'scope' not in cert:continue
                scope=cert['scope']
                layout=scope['layout']
                layouts.add((row['program'],json.dumps(layout)))
                certs[json.dumps(layout)]=cert
                producers=Counter(n for _,_,ws in layout for n,_ in ws if n>=0)
                c['fork']+=int(any(v>1 for v in producers.values()))
                c['join']+=int(any(len({n for n,_ in wires if n>=0})>=2 for _,_,wires in layout))
                c['without_edge']+=int(not producers)
                c['saved_slots']+=cert.get('composition',{}).get('binding_tokens_saved',0)
                c['nested']+=int(any('graph' in q and q['token'] in scope['owners'] for q in row.get('tape',[])))
            if not row['calls']:continue
            job=recover(seed,jobs)
            assert str(job.program)==row['program']
            regs=row['registry']
            with t.open_world(job.program,binary=t.LIB) as env:
                for layout,at,_ in regs:
                    env=env.registered(layout,at)
                rc,frames=env(job.initial,row['tape'],[r[0] for r in regs],report_layout_origins=True)
            assert rc['credit']==row['receipts']
            used=set()
            for q,_ in row['calls']:
                idx=q['graph']['layout']
                if idx<row['prior']:
                    c['historical_calls']+=1
                    continue
                layout=regs[idx][0]
                cert=certs[json.dumps(layout)]
                scope=cert['scope']
                used.add(idx)
                i=row['tape'].index(q)
                gain=sum(sign*rooted_reward(row['tape'],rc,frames,0,i+k)['effective'] for k,sign in enumerate((1,-1)))
                refs=[[p['address']['token'],p['address']['op'],p['version']] for p in q['graph']['boundary']]
                changed=refs!=scope['refs']
                c['changed']+=int(changed)
                internal={child for root,child,_,_ in invocation_claims(frames) if root==q['token']}
                accepted={a['token'] for f in frames for a in f['accepted']}
                complete=len(internal)+1==len(layout) and internal.union({q['token']})<=accepted
                c['complete']+=int(complete)
                if gain>0:
                    nested=any('graph' in u and u['token'] in scope['owners'] for u in row['tape'])
                    c['positive']+=1
                    c['positive_complete']+=int(complete)
                    c['positive_nested']+=int(nested and complete)
                    c['positive_changed']+=int(changed and complete)
                    c['positive_edges']+=int(complete and any(n>=0 for _,_,ws in layout for n,_ in ws))
                    cases.append(dict(seed=seed,program=row['program'],initial=job.initial,receipt=rc,cert=cert,request=q,
                                      effective=gain,complete=complete,changed=changed,nested=nested,tape=row['tape'],
                                      choices=row['choices'],registry=regs))
            c['used']+=len(used)
    assert len(seen)==16384 and all(c['worlds']==1024 for c in totals.values())
    with gzip.open(folder/'productive.json.gz','wt') as f:
        json.dump(cases,f)
    data=dict(version=2,rounds=totals,unique_layouts=len(layouts),rejections=reasons,totals=sum(totals.values(),Counter()))
    (folder/'learning.json').write_text(json.dumps(data,indent=2))
    print(folder.name,data['totals'],flush=True)

from pathlib import Path
from copy import deepcopy
from collections import Counter
import json,os,sys
from exploration_rloo import open_world
from autonomous_bake.draft import digest
os.environ['CEM_STRICT_PREFIX_PAID']='0'
base=Path(sys.argv[1]);out=[]
for case in json.loads((base/'three-independent-witnesses.json').read_text()):
    tape=case['tape']; regs=case['registration']; layouts=[a for a,_,_ in regs]
    with open_world(Path(case['program']),binary=Path('/tmp/cem-prefix-snapshot-target/release/libcem_cohort_native.dylib')) as env:
        for layout,at,_ in regs:env=env.registered(layout,at)
        rc,ff=env(case['initial'],tape,layouts,report_layout_origins=True)
        assert rc['final']==case['receipt']['final']
        roots={q['token'] for q in tape if 'graph' in q and dict(rc['credit']['origins']).get(q['token'],0)>0}
        accepted={a['token']:a for f in ff for a in f['accepted']}
        rename={};expanded=deepcopy(tape)
        for q in expanded:
            if q['token'] in roots:del q['graph']
        for f in ff:
            for owner,child,rule,parents in f['layout_feedback']['claims']:
                if owner in roots and child in accepted:
                    new=max(q['token'] for q in expanded)+1;rename[child]=new
                    a=accepted[child]
                    expanded.append(dict(token=new,run=a['run'],rule=rule,parents=deepcopy(a['parents'])))
        for q in expanded:
            for p in q['parents']:
                a=p['address'];a['token']=rename.get(a['token'],a['token'])
        rq=sorted(expanded,key=lambda q:q['run'])
        row=dict(seed=case['world'],actual_paid=len(tape),expanded_paid=len(rq),
                 cost_symbols_bake=sum(k in ('begin','cell','cancel','commit') for k,_ in case['actions']),
                 page_capacity=max(Counter(q['run'] for q in rq).values()),final_equal=None)
        if len(rq)<=16 and row['page_capacity']<=4:
            rr,_=env(case['initial'],rq,layouts,report_layout_origins=True)
            row.update(final_equal=rr['final']==rc['final'],effective_expanded=sum(dict(rr['credit']['origins']).get(q['token'],0) for q in rq if q['parents']),effective_original=case['reward']['effective'])
            row['expanded_credit']=rr['credit']
            row['original_credit']=rc['credit']
            row['original_tokens']=[q['token'] for q in tape]
            row['renamed_internal']=rename
        out.append(row)
(base/'expanded-cases.json').write_text(json.dumps(out,indent=2))
print(out)

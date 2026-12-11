import os,json
from pathlib import Path
def log_rows(jobs, rows, kind):
    with (Path(os.environ['CEM_ARM_RESULTS'])/f'{kind}-{os.getpid()}.jsonl').open('a') as f:
        for job,r in zip(jobs,rows,strict=True):
            pref=job.prefix.open() if job.prefix else {}
            nr=len(pref.get('registry',[]));nt=len(pref.get('tape',[]))
            regs=r['registrations']
            choices=r['choices'][r['suffix_offset']:]
            calls=[(q,dict(r['receipt']['credit']['origins']).get(q['token'],0)) for q in r['tape'][nt:] if 'graph' in q]
            options=sum(a[0]=='bake' for dec in r['public_decisions'][r['suffix_offset']:] for a in dec['domain'])
            doc=dict(seed=job.seed,program=str(job.program),restored=bool(pref),round=os.getenv('AUDIT_R'),new=regs[nr:],prior=nr,picks=sum(k in ('begin','bake','compose') for k,_ in choices),options=options,calls=calls)
            doc.update(ticks=r['reward']['ticks'],effective=r['reward']['effective'],certs=[{k:v for k,v in c.items() if k!='pointer'} for c in r['certificates'] if 'stop' in c or c.get('options')], decisions=len(choices), counts=r['receipt']['counts'], choices=choices, native=r['receipt']['layout'].get('counts',{}), receipts=r['receipt']['credit'])
            doc['bakes']=[(x['run'],x['chosen']) for x in r['public_decisions'][r['suffix_offset']:] if x['chosen'][0]=='bake']
            if calls or regs[nr:]:
                doc.update(registry=regs,tape=r['tape'],layout=r['receipt']['layout'],pubs=r['pubs'])
            f.write(json.dumps(doc)+'\n')

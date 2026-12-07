"""Independent normal starts. Typed ground-term coverage is computed after rollout only."""
import gzip
import json
import time
from pathlib import Path
from reference_graph import reference,supported


def evaluate(f,ckpt,split,destination=None):
    import latent_foundation_eval as e
    import torch
    model=f.init('E')
    ck=torch.load(ckpt,weights_only=False);model.load_state_dict(ck['model']);torch.set_num_threads(1)
    rows=[]
    with torch.no_grad():
        for x in e.panel(split):
            p=e.location(x);cat=e.base_catalog(p)
            with e.receiver(p,binary=e.c.s.n.BIN) as env:
                ref=e.episode(model,env,x,cat,1,0,guide=x['tape'],event_mode='unified_query',retain=False)
            graph=ref['receipt']['final'];expected=e.s.t.gen.digest(sorted(e.s.t.gen.digest(v) for v in graph))
            assert expected==x['final']
            goals=reference(graph);goals-=supported(x['x'],goals)
            start=time.monotonic()
            with e.receiver(p,binary=e.c.s.n.BIN) as env:
                r=e.episode(model,env,x,cat,1,x['seed']+780001,event_mode='unified_query',retain=False)
            elapsed=time.monotonic()-start
            h=e.s.t.gen.digest(sorted(e.s.t.gen.digest(v) for v in r['receipt']['final']))
            got=supported(r['receipt']['final'],goals)
            origins=dict(r['receipt']['credit']['origins'])
            consumers=sum(origins.get(q['token'],0)>0 and any(a['address']['token']>0 for a in q['parents']) for q in r['tape'])
            rows.append(dict(program=str(p),seed=x['seed'],positive=bool(x['tape']),goals=len(goals),covered=len(got),
                             complete=h==expected and r['choices'][-1][0]=='end',cross_run=consumers,
                             inference_wall=elapsed,**r['reward']))
    out=destination if destination is not None else ckpt.parent/f'coverage-{split}-{ck["cells"]}.json'
    out.write_text(json.dumps(rows))
    return rows

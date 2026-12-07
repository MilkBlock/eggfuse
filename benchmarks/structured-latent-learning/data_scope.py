"""Count observed training examples; distinguish complete native starts, cuts, and repeat exposure."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import latent_foundation_train as f


def identity(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def audit(out):
    m=json.loads((f.OUT/'manifest.json').read_bytes())
    excluded={i for i,reason in m['skips']}
    worlds=set();paths=set();programs=set();structures=set()
    for i,x in enumerate(f.data()):
        if i in excluded:continue
        p=str(f.location(x));w=identity([p,x['x']]);worlds.add(w);programs.add(p);paths.add((w,identity(x['tape'])))
        if x.get('family'):structures.add(x['family'])
    masks=f.gz(m['masks'])
    admission={r['state'] for r in masks}
    initial=[]
    with gzip.open('/Volumes/EggFuseWorkspace/state-completion-v1/completion.jsonl.gz','rt') as fp:
        for r in map(json.loads,fp):
            if r['source']=='initial':
                x=r['x'];initial.append((identity([str(f.location(x)),x['x']]),r))
    # Mirror the massive RLOO split ordering, then check membership in the base corpus itself.
    import latent_delta_run as runtime
    dedup={runtime.ld.canonical([str(f.location(r['x'])),r['x']['x']]):key for key,r in initial}
    held=[dedup[k] for k in sorted(dedup,key=lambda k:hashlib.sha256(k.encode()).digest())[:32]]
    observed_cuts={key for key,r in initial if r['state_id'] in admission}
    summary=dict(base_rows=m['accepted'],unique_program_paths=len(programs),unique_recorded_initials=len(worlds),
        distinct_initial_and_signed_tape=len(paths),named_generator_families=sorted(structures),
        completion_cut_exposures=len(masks),distinct_cut_ids=len(admission),compiled_completion_pages=sum(1 for _ in f.rows(m['pages'])),
        rl_heldout_graphs=len(held),rl_heldout_initials_in_base_ce=sum(w in worlds for w in held),
        rl_heldout_initials_in_completion_ce=sum(w in observed_cuts for w in held),
        manifest_sha256=f.sha(f.OUT/'manifest.json'))
    (out/'data-scope.json').write_text(json.dumps(summary,indent=2))


if __name__=='__main__':audit(Path(sys.argv[1]))

import collections
import hashlib
import json
import sys
from pathlib import Path
import latent_foundation_train as f
from recursion_eval import panel


def keys(x):
    return str(f.location(x)),hashlib.sha256(json.dumps(x['x'],sort_keys=True,separators=(',',':')).encode()).hexdigest()


xs=f.data()
m=json.loads((f.OUT/'manifest.json').read_bytes())
ex={i for i,r in m['skips']}
train={keys(x) for i,x in enumerate(xs) if i not in ex}
programs={p for p,_ in train}
# State-completion originates from additional training sources; include those initial contexts.
supp=Path('/Volumes/EggFuseWorkspace/state-completion-v1/completion.jsonl.gz')
for r in f.rows(supp):
    x=r['x'];train.add(keys(x));programs.add(str(f.location(x)))
results={}
for name in ('dev','final'):
    samples=panel(name)
    results[name]=[dict(program=p,seen_initial=(p,h) in train,seen_program=p in programs,
                            family=x.get('family'),identity=h,positive=bool(x['tape'])) for x in samples for p,h in [keys(x)]]
Path(sys.argv[1]).write_text(json.dumps(results,indent=2))

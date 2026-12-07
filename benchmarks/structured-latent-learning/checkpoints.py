"""Validate source, optimizer, RNG, cursor, sample count and metric continuity without updating."""
import hashlib
import json
from pathlib import Path
import sys

import latent_foundation_train as f


def verify(root):
    paths={'Hash128':root,'Ordered128':root/'ordered','Hash256':root/'hash256','Ordered256':root/'ordered256'}
    index={}
    for name,d in paths.items():
        folder=d/'E';ck=f.torch.load(folder/'last.pt',weights_only=False)
        config=ck['cfg'];model_state=ck['model']
        step=int(ck['step']);cells=int(ck['cells'])
        ledger=[json.loads(l) for l in (folder/'curve.jsonl').read_text().splitlines()]
        assert cells>=500000 and step==len(ledger) and cells==ledger[-1]['cells'] and ck['cursor']==16*step
        assert config['corpus']==f.sha(f.OUT/'manifest.json') and ck['rng'].dtype==f.torch.uint8
        assert all(f.torch.isfinite(v).all() for v in model_state.values())
        states=ck['adam']['state'];assert states and all(int(v['step'])==step for v in states.values())
        assert all(f.torch.isfinite(s[k]).all() for s in states.values() for k in ('exp_avg','exp_avg_sq'))
        derived=hashlib.sha256((folder/'last.pt').read_bytes()).hexdigest()
        assert derived==hashlib.sha256((folder/f'mark-{cells}.pt').read_bytes()).hexdigest()
        stamp=sorted(ck['crossings'])
        missing=[n for n in stamp if (n%10000)<256 and not (folder/f'native-{n}.json').is_file()]
        if name=='Hash128':
            missing=[n for n in missing if not (f.OUT/'E'/f'native-{n}.json').is_file()]
        assert not missing,missing
        index[name]=dict(path=str(folder/'last.pt'),sha256=derived,params=config['params'],step=step,cells=cells,
                       rng_sha256=hashlib.sha256(ck['rng'].numpy().tobytes()).hexdigest(),examples_seen=len(ck['seen']),
                       optimizer_tensors=len(states),cursor=ck['cursor'],corpus=config['corpus'],supervised=ck['actions'],
                       latest_ledger=str(folder/'curve.jsonl'),mlflow=(folder/'mlflow-url.txt').read_text().strip())
    (root/'CHECKPOINTS.json').write_text(json.dumps(index,indent=2))


if __name__=='__main__':verify(Path(sys.argv[1]))

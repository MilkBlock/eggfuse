"""Continue the frozen 32K Hash E control into a fresh external directory."""
import shutil
import sys
from pathlib import Path
import latent_foundation_train as f


def resume(out):
    f.safe()
    if not out.resolve().is_relative_to(Path('/Volumes/EggFuseWorkspace')):raise ValueError('external storage required')
    original=f.OUT
    out.mkdir(parents=True,exist_ok=True)
    config=out/'representation.json'
    if not config.exists():config.write_text('{"width":128,"representation":"hash"}')
    folder=out/'E';folder.mkdir(parents=True,exist_ok=True)
    if not (out/'manifest.json').exists():(out/'manifest.json').symlink_to(original/'manifest.json')
    if not (folder/'last.pt').exists():
        if (folder/'curve.jsonl').exists():raise ValueError('incomplete destination')
        for name in ('last.pt','curve.jsonl'):
            shutil.copy2(original/'E'/name,folder/name)
    c=f.torch.load(folder/'last.pt',weights_only=False)
    assert c['cfg']['corpus']==f.sha(original/'manifest.json') and c['cfg']['scope']=='WF'
    if c['step']==1277:assert c['cells']==32777 and c['cursor']==20432
    f.OUT=out
    f.train('E',500000)


if __name__=='__main__':resume(Path(sys.argv[1]))

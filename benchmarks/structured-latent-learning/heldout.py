"""Run the same never-trained-on program panel on fixed endpoints, with no search or retries."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import latent_foundation_train as f
from coverage_panel import evaluate


def test(root):
    f.safe()
    for checkpoint in (Path(x) for x in sys.argv[2:]):
        out=root/(checkpoint.parent.name+'-final.json')
        if not out.exists():evaluate(f,checkpoint,'final',out)
        rows=json.loads(out.read_bytes())
        g=lambda key:sum(r[key] for r in rows)
        print(checkpoint.parent.name,g('goals'),g('covered'),g('effective'),g('cross_run'),
              sum(r['positive'] and r['complete'] for r in rows),g('ticks'),flush=True)


if __name__=='__main__':test(Path(sys.argv[1]))

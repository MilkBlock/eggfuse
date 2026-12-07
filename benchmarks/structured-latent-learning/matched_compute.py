"""Compare the last published checkpoint affordable to every model; select on compute only."""
import json
from pathlib import Path
import subprocess
import sys
import time


def measure(root,launcher):
    dirs={'Hash128':root,'Ordered128':root/'ordered','Hash256':root/'hash256','Ordered256':root/'ordered256'}
    table={}
    for name,d in dirs.items():
        folder=d/'E'
        curve={r['cells']:r for r in map(json.loads,(folder/'curve.jsonl').read_text().splitlines())}
        cost=json.loads((folder/'sampled-flops.json').read_bytes())
        rate=sum(r['flops'] for r in cost)/sum(r['cells'] for r in cost)/1e9
        table[name]=[]
        for f in folder.glob('mark-*.pt'):
            n=int(f.stem.split('-')[1]);j=curve[n]
            table[name].append((n,rate*n,j['elapsed']))
    records=[]
    for col,label in ((1,'training_gflops_estimated'),(2,'learning_seconds')):
        cap=min(max(r[col] for r in a) for a in table.values())
        for name,root_path in dirs.items():
            n,g,s=max((r for r in table[name] if r[col]<=cap),key=lambda r:r[col])
            dest=root_path/'E'/f'coverage-dev-{n}.json'
            if not dest.exists():
                subprocess.run([launcher,str(Path(__file__).with_name('foundation.py')),str(root_path),'graph-dev',str(n)],check=True)
            rs=json.loads(dest.read_bytes())
            records.append(dict(budget_kind=label,budget=cap,arm=name,cells=n,estimated_gflops=g,learning_seconds=s,
                                covered=sum(r['covered'] for r in rs),goals=sum(r['goals'] for r in rs),
                                effective=sum(r['effective'] for r in rs),ticks=sum(r['ticks'] for r in rs)))
    (root/'matched-compute.json').write_text(json.dumps(records,indent=2))


if __name__=='__main__':
    root=Path(sys.argv[1])
    while not all(any((root/d/'E').glob('wall-budget-500*.json')) for d in ('','ordered','hash256','ordered256')):
        time.sleep(30)
    measure(root,sys.argv[2])

"""Refresh exports during training. Run equal-wall tests once all four learners have finished."""
from pathlib import Path
import os
import subprocess
import sys
import time


def main(out,launcher,plot_python):
    here=Path(__file__).resolve().parent
    roots=[out,out/'ordered',out/'hash256',out/'ordered256']
    while True:
        subprocess.run([plot_python,str(here/'figures.py'),str(out)],check=True)
        subprocess.run([sys.executable,str(here/'results.py'),str(out)],check=True)
        checkpoints=[]
        for root in roots:
            names=list((root/'E').glob('coverage-final-*.json'))
            if names:
                n=int(names[0].stem.split('-')[-1])
                if (root/'E'/f'final-{n}.json').exists():checkpoints.append((root,n))
        if len(checkpoints)==len(roots):break
        time.sleep(60)
    for root,n in checkpoints:
        if not (root/'E'/f'wall-budget-{n}.json').exists():
            subprocess.run([launcher,str(here/'foundation.py'),str(root),'wall',str(n)],check=True)
    subprocess.run([sys.executable,str(here/'results.py'),str(out)],check=True)
    subprocess.run([plot_python,str(here/'figures.py'),str(out)],check=True)


if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2],sys.argv[3])

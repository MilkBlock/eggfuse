"""Evaluate every post-update 10K crossing, including on stopped research branches."""
from pathlib import Path
import subprocess
import sys
import time


def watch(root, launcher):
    branches=[root/name for name in ('graph-net','graph-coverage')]
    while True:
        for arm in branches:
            for ck in sorted((arm/'E').glob('mark-*.pt')):
                n=int(ck.stem.split('-')[-1])
                if not (ck.parent/f'native-{n}.json').exists():
                    subprocess.run([launcher,str(Path(__file__).with_name('foundation.py')),str(arm),'native',str(n)],check=True)
        if all((arm/'dev-1024.json').exists() or (arm/'stopped.json').exists() for arm in branches):
            return
        time.sleep(5)


if __name__=='__main__':watch(Path(sys.argv[1]),sys.argv[2])

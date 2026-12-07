"""Consume actual paid-exposure checkpoints produced by the long RLOO branch."""
from pathlib import Path
import subprocess
import sys
import time


def watch(root, launcher):
    for name in ('graph-net','graph-coverage'):
        arm=root/name
        while True:
            for ck in sorted((arm/'E').glob('mark-*.pt')):
                n=int(ck.stem.split('-')[-1])
                if not (ck.parent/f'native-{n}.json').exists():
                    subprocess.run([launcher,str(Path(__file__).with_name('foundation.py')),str(arm),'native',str(n)],check=True)
            if (arm/'dev-1024.json').exists():break
            time.sleep(5)


if __name__=='__main__':watch(Path(sys.argv[1]),sys.argv[2])

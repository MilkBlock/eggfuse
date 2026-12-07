from pathlib import Path
import subprocess
import sys
import time


def main(out,launcher):
    roots=[out,out/'ordered',out/'hash256',out/'ordered256']
    while True:
        for root in roots:
            folder=root/'E'
            for ck in sorted(folder.glob('mark-*.pt')):
                n=int(ck.stem.split('-')[1])
                if not any(0<=n-k<256 for k in (32768,131072,500000)):continue
                modes=['graph-dev']
                if n>=500000:modes.append('graph-final')
                if n>=500000 and root==out:modes.append('final')
                for mode in modes:
                    name=('coverage-'+mode[6:]) if mode.startswith('graph-') else mode
                    if not (folder/f'{name}-{n}.json').exists():
                        subprocess.run([launcher,str(Path(__file__).with_name('foundation.py')),str(root),mode,str(n)],check=True)
        if all(any((root/'E').glob('coverage-final-500*.json')) for root in roots):return
        time.sleep(15)


if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2])

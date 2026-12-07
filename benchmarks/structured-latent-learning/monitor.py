"""Evaluate each immutable post-update checkpoint once; keep final panel sealed until completion."""
import subprocess
import sys
import time
from pathlib import Path


def watch(root, launcher):
    seen = {}
    while True:
        for p in sorted((root/'E').glob('mark-*.pt')):
            cells = int(p.stem.split('-')[1])
            modes = []
            # Batch 16 with finite horizon 16 consumes at most 256 Cells per update.
            if cells%10000 < 256:
                modes.append('native')
            if any(0 <= cells-limit < 256 for limit in (8192,32768,131072,500000)):
                modes.append('dev')
            if 500000<=cells<500256:
                modes.append('final')
            for mode in modes:
                key=(cells,mode)
                target=p.parent/f'{mode}-{cells}.json'
                if key in seen or target.exists():
                    continue
                subprocess.run([launcher,str(Path(__file__).with_name('foundation.py')),str(root),mode,str(cells)],check=True)
                seen[key]=True
        if any((root/'E').glob('final-500*.json')):
            return
        time.sleep(8)


if __name__=='__main__':
    watch(Path(sys.argv[1]),sys.argv[2])

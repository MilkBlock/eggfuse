"""Evaluate each complete run once. No concurrent checkpoint writes are read."""
import subprocess
import sys
import time
from pathlib import Path
here=Path(__file__).resolve().parent
base=Path(sys.argv[1])
for name in sys.argv[3:]:
    folder=base/name
    until=time.monotonic()+480
    while not (folder/'working-16.pt').exists() and time.monotonic()<until:
        if (base/f'{name}.log').exists() and 'Traceback' in (base/f'{name}.log').read_text():
            break
        time.sleep(5)
    if not (folder/'working-16.pt').exists() or (folder/'independent-16.json.gz').exists():
        continue
    subprocess.run([here.parent/'run',here/'evaluate_composition.py',folder,sys.argv[2]],check=True)

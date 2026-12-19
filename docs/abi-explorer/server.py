"""Serve the EggFuse ABI Doc and its inline replay component through one AideDoc Portal."""

import argparse
import signal
import sys
from pathlib import Path

from aidedoc.server import Portal, Workspace

ROOT = Path(__file__).resolve().parent
# Support -I without searching the caller's working directory.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from replay import Samples
from replay.portal import ABIHandler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path, help="Directory containing verified local release exports")
    parser.add_argument("--port", type=int, default=8735)
    args = parser.parse_args()
    workspace = Workspace(ROOT.parents[1])
    data = Samples(args.folder)
    if not data.meta:
        raise SystemExit("No verified sample exports in the supplied folder")
    with Portal(("127.0.0.1", args.port), workspace) as site:
        site.samples = data
        site.RequestHandlerClass = ABIHandler
        signal.signal(signal.SIGTERM, signal.default_int_handler)
        try:
            print(
                f"EggFuse ABI Doc http://127.0.0.1:{site.server_port}/reference?page=dataset-quality&review=off",
                flush=True,
            )
            site.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

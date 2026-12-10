"""Paired Native receiver test on reconstructed FCD V2 END prefixes."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import tempfile


def audit(worker, root, output):
    witnesses = json.loads((root / "watermark.json").read_text())
    summary = Counter()
    with tempfile.TemporaryDirectory() as tmp, gzip.open(output, "wt") as out:
        for path, witness in sorted(witnesses.items()):
            state = json.loads(gzip.decompress((root / "states" / path).read_bytes()))
            prefix = json.loads(state["prefix"]["payload"])
            source = state["source"]
            tape = prefix["tape"]
            assert source["remaining_page"] > 0 and source["paid"] == len(tape)
            assert tape == state["baseline"]["tape"]
            old = witness["late"]
            named = dict(old, current_snapshot=True)
            invalid = dict(named, parents=[dict(p, version=p["version"] + 1) for p in named["parents"]])
            packets = [[], [old], [named], [invalid], [named]]
            room_for_two = source["remaining_page"] >= 2 and len(tape) + 2 <= 16
            if room_for_two:
                packets.append([old, dict(named, token=named["token"] + 1)])
            inputs = [dict(initial=prefix["initial"], through=source["run"], requests=tape + extra)
                      for extra in packets]
            lines = subprocess.check_output(
                [worker, source["program"], str(Path(tmp) / "frames"), "--propose"],
                input="".join(json.dumps(packet) + "\n" for packet in inputs), text=True)
            base, strict, late, bad, repeat, *mixed = map(json.loads, lines.splitlines())
            for key in ("credit", "counts", "final"):
                assert base[key] == state["baseline"]["receipt"][key], (path, key)
            assert late == repeat
            assert strict["counts"]["accepted"] == bad["counts"]["accepted"] == base["counts"]["accepted"]
            assert strict["final"] == bad["final"] == base["final"]
            assert strict["counts"]["rejected"].get("untriggered_rule", 0) == base["counts"]["rejected"].get("untriggered_rule", 0) + 1
            assert bad["counts"]["rejected"].get("version", 0) == base["counts"]["rejected"].get("version", 0) + 1
            if mixed:
                assert mixed[0]["counts"]["accepted"] == late["counts"]["accepted"]
                assert mixed[0]["counts"]["rejected"] == strict["counts"]["rejected"]
                assert mixed[0]["final"] == late["final"]
                summary["mixed_controls"] += 1
            token = named["token"]
            ops = dict(late["credit"]["origins"]).get(token, 0)
            accepted = late["counts"]["accepted"] - base["counts"]["accepted"]
            def rows(receipt):
                return {json.dumps(row, sort_keys=True) for row in receipt["final"]}
            added = len(rows(late) - rows(base))
            removed = len(rows(base) - rows(late))
            summary.update(states=1, accepted=accepted, productive=int(ops > 0), credited_ops=ops,
                           added_rows=added, removed_rows=removed)
            json.dump(dict(state=path, request=named, added=added, removed=removed, ops=ops,
                           accepted=accepted, baseline=base["credit"], late=late["credit"],
                           stale_rejections=bad["counts"]["rejected"]), out)
            out.write("\n")
    return dict(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("worker", "root", "output"):
        parser.add_argument(name, type=Path)
    print(json.dumps(audit(**vars(parser.parse_args())), indent=2))

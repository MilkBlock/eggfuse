"""Issue sampled late-page targets alone at their exact public pre-Submit observation."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from billion_cell_corpus import World, verified_members
from binding_egg import unpack
from ccp_v01 import Client
from cell_kv_runtime import Instances
from credit_scale_buffer import submit
from discrete_draft import Cell
from int_parameters import digest
from rule_publication import publication_observer, read_rule_frame


def ports(frame, uid):
    return {
        (a["op"], p["table"], tuple(p["hashes"]))
        for a, p in frame["updates"]
        if a["token"] == uid
    }


def normalized_outputs(rows, w):
    normalized = set()
    for op, t, hashes in rows:
        spec = w.prog["recipe"]["tables"][t]
        generated = (
            spec["kind"] == "constructor"
            and spec["schema"][-1]["name"] == "@" + spec["name"] + "Sort"
        )
        normalized.add((op, t, hashes[:-1] if generated else hashes))
    return normalized


def fork(data, focus, runtime, scratch):
    w = World(json.loads(data["program"]))
    before = Instances(w, True)
    expected = Instances(w, True)
    at_run, at_page, at_slot = focus
    target_uid = None
    original_uid = None
    isolated = set()
    normal = set()
    with tempfile.TemporaryDirectory(dir=scratch) as temp:
        ir = Path(temp) / "program.json"
        ir.write_bytes(data["program"])
        full = Path(temp) / "full.json"
        subset = Path(temp) / "partial.json"
        reference = json.loads(
            subprocess.check_output(
                [runtime, "reference", ir, "-", "audit", "--export", full]
            )
        )
        if reference["state_sha"] != data["teacher_graph"]:
            raise ValueError("native reference differs from Teacher")
        cmd = [
            runtime,
            "online-ccp-v0.1",
            ir,
            "-",
            "audit",
            "--export",
            subset,
            "--ept-origins",
            "--address-seed",
            str(data["address_seed"]),
        ]
        with (
            publication_observer(True) as (rd, _, env),
            subprocess.Popen(cmd, stdin=-1, stdout=-1, env=env) as proc,
        ):
            client = Client(proc, 512, data["program_sha"])
            try:
                for frame, pages in data["frames"]:
                    native = json.loads(proc.stdout.readline())
                    unpack(proc.stdout, native)
                    native["rule_state"], native["check_dirty"] = read_rule_frame(
                        rd, native
                    )
                    before.update(native)
                    expected.update(frame)
                    if target_uid is not None:
                        isolated.update(ports(native, target_uid))
                        normal.update(ports(frame, original_uid))
                    if native.get("final_publication"):
                        continue
                    client.run, client.epoch = native["run"], native["epoch"]
                    for p, page in enumerate(pages):
                        if target_uid is not None:
                            break
                        if (client.run, p) == (at_run, at_page):
                            actual = digest(before.snapshot(w, native))
                            if actual != digest(expected.snapshot(w, frame)):
                                raise ValueError(
                                    "fork did not reach the same pre-Submit state"
                                )
                            rid, refs, reply = page[at_slot]
                            original_uid = reply[0]
                            (result,) = submit(client, [Cell(rid, refs)], 1)
                            target_uid = result[0]
                            if result[1:] != list(reply[1:]):
                                raise ValueError("different isolated native response")
                            break
                        replies = submit(
                            client, [Cell(r, refs) for r, refs, _ in page], 512
                        )
                        if [tuple(r) for r in replies] != [r for _, _, r in page]:
                            raise ValueError("prefix receipt mismatch")
                        for rid, refs, reply in page:
                            for m in (before, expected):
                                m.acknowledge(client, rid, refs, reply)
                                if not reply[1]:
                                    m.begin(reply[0], rid, refs)
                    client.seal()
                report = json.loads(proc.stdout.readline())
                if proc.wait() or target_uid is None:
                    raise ValueError("incomplete isolated branch")
            finally:
                client.close()

        # Native exports include dynamic constructor IDs. The declared relation's arguments
        # and function values are the user's actual observable computation.
        def logical(path):
            out = set()
            schema = {t["name"]: t for t in w.prog["recipe"]["tables"]}
            for row in json.loads(path.read_bytes())["rows"]:
                if row["subsumed"]:
                    continue
                t = schema[row["table"]]
                generated = (
                    t["kind"] == "constructor"
                    and t["schema"][-1]["name"] == "@" + t["name"] + "Sort"
                )
                vals = row["values"][:-1] if generated else row["values"]
                # Mutable BCRate min-values may subsequently change; compare exported
                # immutable relation rows only here and compare rate via its own typed port.
                if t["kind"] == "constructor":
                    out.add((row["table"], json.dumps(vals)))
            return out

        excess = logical(subset) - logical(full)
    gain = dict(report["ept"]["origins"]).get(target_uid, 0)
    if (
        excess
        or not gain
        or gain != data["origins"][original_uid]
        or normalized_outputs(isolated, w) != normalized_outputs(normal, w)
    ):
        raise ValueError(
            (
                "isolated effect mismatch",
                gain,
                data["origins"][original_uid],
                isolated,
                normal,
            )
        )
    return dict(
        index=data["index"],
        family=data["family"],
        run=at_run,
        page=at_page,
        slot=at_slot,
        pre_state_sha=actual,
        rule=rid,
        original_uid=original_uid,
        isolated_uid=target_uid,
        verified_ops=gain,
        typed_output_ports=len(normal),
        identical_physical_outputs=isolated == normal,
        exported_immutable_rows_outside_reference=len(excess),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--runtime", type=Path, required=True)
    a = p.parse_args()
    seen = set()
    reports = []
    for shard in sorted(a.root.glob("shard-*.zip")):
        for _, data in verified_members(shard):
            if data["family"] in seen:
                continue
            seen.add(data["family"])
            for f, pages in data["frames"]:
                if not pages:
                    continue
                pidx = len(pages) // 2
                page = pages[pidx]
                productive = [
                    i
                    for i, (_, _, reply) in enumerate(page)
                    if data["origins"].get(reply[0], 0) > 0
                ]
                if productive:
                    reports.append(
                        fork(
                            data,
                            (f["run"], pidx, productive[-1]),
                            a.runtime,
                            a.root / "scratch",
                        )
                    )
            if len(seen) >= 5:
                break
        if len(seen) >= 5:
            break
    path = a.root / "singleton-forks.json"
    path.write_text(json.dumps(reports, indent=2))
    print("native singleton checks", len(reports), "families", sorted(seen))


if __name__ == "__main__":
    main()

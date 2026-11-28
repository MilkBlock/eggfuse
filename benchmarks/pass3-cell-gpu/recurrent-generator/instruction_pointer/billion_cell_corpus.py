"""Produce, verify and read native training shards. All teacher discovery happens offline."""

import argparse
import collections
import fcntl
import gzip
import hashlib
import json
import os
import pickle
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
from compression import zstd

from billion_cell_worlds import RESERVED, TRAIN, VERSION, varied_source
from binding_egg import unpack
from ccp_v01 import Client
from cell_kv_runtime import Instances
from credit_scale_buffer import submit
from discrete_draft import Cell
from int_parameters import StructuralBake, digest
from rule_publication import publication_observer, read_rule_frame


def sha(x):
    return hashlib.sha256(x).hexdigest()


class World:
    def __init__(self, program):
        self.prog = program
        self.tabs = [r["name"] for r in program["recipe"]["tables"]]
        self.roles = [
            [self.tabs.index(row["table"]) for row in r["interface"]["rows"]]
            for r in program["recipe"]["rules"]
        ]
        self.layouts = [
            [(rid, 0, [(-1, j) for j in range(len(roles))])]
            for rid, roles in enumerate(self.roles)
        ]
        self.primitives = len(self.roles)

    def menu(self, rules):
        return [r for r in range(self.primitives) if r in rules]


def lock_splits(home, previous):
    destination = home / "split.json"
    if destination.exists():
        return json.loads(destination.read_text())
    manifest = json.loads((previous / "split.json").read_text())
    with gzip.open(previous / "corpus.pkl.gz", "rb") as f:
        cats, rows = pickle.load(f)
    held_catalogs = set()
    held_templates = set()
    for split in ("validation", "binding_test"):
        used = collections.defaultdict(set)
        for _, cid, _, labels, _ in rows[split]:
            used[cid].update(t for t, _ in labels)
        for cid, tids in used.items():
            prog, layouts, _ = cats[cid]
            rules = StructuralBake(prog).rules
            sig = [
                digest([(rules[r].key, wire) for r, _, wire in body])
                for body in layouts
            ]
            held_catalogs.add(digest(sig))
            held_templates.update(sig[t] for t in tids)
    value = dict(
        version=VERSION,
        training_families=TRAIN,
        reserved_families=RESERVED,
        held_catalogs=sorted(held_catalogs),
        held_targets=sorted(held_templates),
        occupied_programs=sorted({r[0][0] for part in rows.values() for r in part}),
        previous_split_sha=digest(manifest),
    )
    temp = destination.with_suffix(".tmp")
    temp.write_text(json.dumps(value, separators=(",", ":")))
    temp.replace(destination)
    return value


def issued_targets(records, origins, excluded):
    selected = set()
    for rid, refs, reply in records:
        if not reply[1] and origins.get(reply[0], 0) > 0 and rid not in excluded:
            selected.add((rid, refs))
    return selected


def credit_source(policy, run):
    if policy == "teacher" or (policy == "teacher-prefix-neural" and run == 1):
        return "teacher"
    return "factorized-random" if policy == "factorized-random" else "neural"


def refs_of(q):
    return tuple(
        (p["address"]["token"], p["address"]["op"], p["version"]) for p in q["parents"]
    )


def sample_one(w, state, policy, rng, model):
    if policy == "factorized-random":
        domains = collections.defaultdict(list)
        for port in state["ports"]:
            domains[port[3]].append(port[0])
        menu = [rid for rid in state["menu"] if all(domains[t] for t in w.roles[rid])]
        if not menu:
            return []
        rid = int(rng.choice(menu))
        return [
            (
                rid,
                tuple(
                    domains[t][int(rng.integers(len(domains[t])))] for t in w.roles[rid]
                ),
            )
        ]
    with torch.no_grad():
        return model.generate(w, state, rng, 1)


def replay_receipts(data, runtime, ir):
    """Independent native reproduction of every response, public rule frame, graph and gain."""
    cmd = [
        runtime,
        "online-ccp-v0.1",
        ir,
        "-",
        "audit",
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
            for old, pages in data["frames"]:
                now = json.loads(proc.stdout.readline())
                unpack(proc.stdout, now)
                now["rule_state"], now["check_dirty"] = read_rule_frame(rd, now)
                if now != old:
                    raise ValueError("independent native publication differs")
                if now.get("final_publication"):
                    continue
                client.run, client.epoch = now["run"], now["epoch"]
                for page in pages:
                    out = submit(
                        client, [Cell(r, refs) for r, refs, _ in page], len(page)
                    )
                    if list(map(tuple, out)) != [v for _, _, v in page]:
                        raise ValueError("independent signed response differs")
                client.seal()
            end = json.loads(proc.stdout.readline())
            if (
                proc.wait()
                or end["state_sha"] != data["final"]["state_sha"]
                or dict(end["ept"]["origins"]) != data["origins"]
            ):
                raise ValueError("independent graph or per-request gains differ")
        finally:
            client.close()


def collect(a, index, fixed):
    family, egg = varied_source(index)
    policy = {0: "neural", 1: "factorized-random", 2: "teacher-prefix-neural"}.get(
        index % 17, "teacher"
    )
    rng = np.random.default_rng(77192717 + index)
    addrseed = (index + 1120147) * 26407
    with tempfile.TemporaryDirectory(dir=a.scratch) as temp:
        tmp = Path(temp)
        src, ir = tmp / "source.egg", tmp / "ir/program.json"
        src.write_text(egg)
        subprocess.run(
            [a.compiler, "compile", "--source", src, "--output", ir.parent],
            stdout=subprocess.DEVNULL,
            check=True,
            stderr=subprocess.PIPE,
        )
        raw = ir.read_bytes()
        program_sha = sha(raw)
        if program_sha in fixed["occupied_programs"]:
            raise ValueError("source overlaps an existing program")
        prog = json.loads(raw)
        w = World(prog)
        rules = StructuralBake(prog).rules
        norm = [
            digest([(rules[r].key, wire) for r, _, wire in body]) for body in w.layouts
        ]
        if digest(norm) in fixed["held_catalogs"]:
            raise ValueError("reserved catalogue structure")
        excluded = {i for i, id_ in enumerate(norm) if id_ in fixed["held_targets"]}
        tape_path = tmp / "teacher.json"
        teacher = json.loads(
            subprocess.check_output(
                [
                    a.runtime,
                    "capture",
                    ir,
                    tape_path,
                    "audit",
                    "--ept-origins",
                    "--address-seed",
                    str(addrseed),
                ]
            )
        )
        tape = json.loads(tape_path.read_bytes())
        if tape["program_sha256"] != program_sha:
            raise ValueError("teacher program mismatch")
        groups = collections.defaultdict(list)
        for q in tape["requests"]:
            groups[q["run"]].append(q)
        frames = []
        mem = Instances(w, True)
        source_counts = collections.Counter()
        schedule = [
            a.runtime,
            "online-ccp-v0.1",
            ir,
            "-",
            "audit",
            "--ept-origins",
            "--address-seed",
            str(addrseed),
        ]
        with (
            publication_observer(True) as (rd, _, env),
            subprocess.Popen(
                schedule, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env
            ) as proc,
        ):
            client = Client(proc, 512, program_sha)
            try:
                for line in iter(proc.stdout.readline, b""):
                    f = json.loads(line)
                    if "role" in f:
                        break
                    unpack(proc.stdout, f)
                    f["rule_state"], f["check_dirty"] = read_rule_frame(rd, f)
                    mem.update(f)
                    pages = []
                    frames.append((f, pages))
                    if f.get("final_publication"):
                        continue
                    client.run, client.epoch = f["run"], f["epoch"]
                    req = groups.pop(client.run, [])
                    use_teacher = policy == "teacher" or (
                        policy == "teacher-prefix-neural" and client.run == 1
                    )
                    if not use_teacher:
                        for _ in range(16):
                            toks = sample_one(
                                w, mem.snapshot(w, f), policy, rng, a.model
                            )
                            if not toks:
                                break
                            replies = submit(
                                client, [Cell(r, refs) for r, refs in toks], 1
                            )
                            page = [
                                (r, tuple(refs), tuple(reply))
                                for (r, refs), reply in zip(toks, replies, strict=True)
                            ]
                            pages.append(page)
                            for rid, refs, reply in page:
                                mem.acknowledge(client, rid, refs, reply)
                                if not reply[1]:
                                    mem.begin(reply[0], rid, refs)
                            source_counts[
                                "random" if policy == "factorized-random" else "neural"
                            ] += len(page)
                        client.seal()
                        continue
                    for start in range(0, len(req), a.page):
                        page = req[start : start + a.page]
                        toks = [(q["rule"], refs_of(q)) for q in page]
                        replies = submit(
                            client, [Cell(r, refs) for r, refs in toks], a.page
                        )
                        if len(replies) != len(page) or any(
                            reply[1] or reply[0] != q["token"]
                            for reply, q in zip(replies, page, strict=True)
                        ):
                            raise ValueError(
                                "named native receipt differs from fresh Teacher"
                            )
                        pages.append(
                            [
                                (r, refs, tuple(reply))
                                for (r, refs), reply in zip(toks, replies, strict=True)
                            ]
                        )
                        source_counts["teacher"] += len(toks)
                        if policy == "teacher-prefix-neural":
                            for rid, refs, reply in pages[-1]:
                                mem.acknowledge(client, rid, refs, reply)
                                if not reply[1]:
                                    mem.begin(reply[0], rid, refs)
                    client.seal()
                if (
                    proc.wait()
                    or groups
                    or "state_sha" not in f
                    or (policy == "teacher" and f["state_sha"] != teacher["state_sha"])
                ):
                    raise ValueError("native terminal graph differs")
            finally:
                client.close()
        origins = dict(f["ept"]["origins"])
        signed = sum(f["ept"]["signed_external"]) + sum(f["ept"]["signed_internal"])
        if sum(origins.values()) != signed:
            raise ValueError("origin sum differs from signed native operation total")
        data = dict(
            version=VERSION,
            index=index,
            family=family,
            policy=policy,
            source=egg,
            program=raw,
            catalog=digest(norm),
            program_sha=program_sha,
            address_seed=addrseed,
            origins=origins,
            excluded=excluded,
            frames=frames,
            final=f,
            teacher_graph=teacher["state_sha"],
        )
        evidence = check_training_rows(data, w)
        positive = evidence["positive"]
        state_count = evidence["states"]
        arity = evidence["arity"]
        if policy != "teacher":
            replay_receipts(data, a.runtime, ir)
        unique_names = len(
            {
                (rid, refs)
                for _, pages in frames
                for page in pages
                for rid, refs, _ in page
            }
        )
        meta = dict(
            index=index,
            program=program_sha,
            catalog=digest(norm),
            family=family,
            issued=sum(source_counts.values()),
            positive=positive,
            states=state_count,
            policy=policy,
            source_counts=source_counts,
            standalone=positive,
            signed_ops=signed,
            arity=arity,
            terminal=f["state_sha"],
            known_publications=sum(bool(p) for _, p in frames),
            by_status=evidence["by_status"],
            standalone_by_source=evidence["source"],
            named_requests=unique_names,
        )
        return zstd.compress(pickle.dumps(data, protocol=5), level=5), meta


def check_training_rows(data, w):
    """Validate every singleton reference using the exact versioned native publication."""
    mem = Instances(w, False)
    positive = states = 0
    arity = collections.Counter()
    reasons = collections.Counter()
    sources = collections.Counter()
    for frame, pages in data["frames"]:
        mem.update(frame)
        if not pages:
            continue
        s = mem.snapshot(w, frame)
        public = {p[0]: p[3] for p in s["ports"]}
        for page in pages:
            if len(page) != 1:
                raise ValueError(
                    "standalone training credit requires a singleton Submit"
                )
            rid, refs, reply = page[0]
            reasons[reply[1]] += 1
            labels = issued_targets(page, data["origins"], data["excluded"])
            for r, parents in labels:
                if r not in s["menu"] or [public[p] for p in parents] != w.roles[r]:
                    raise ValueError("positive target outside typed domain")
                positive += 1
                states += 1
                arity[len(parents)] += 1
                sources[credit_source(data["policy"], frame["run"])] += 1
            if not reply[1]:
                mem.begin(reply[0], rid, refs)
    return dict(
        positive=positive, states=states, arity=arity, by_status=reasons, source=sources
    )


def examples(data, positive_ordinals=None):
    """Lazily yield exact public pre-Submit states with verified complete target sets."""
    w = World(json.loads(data["program"]))
    mem = Instances(w, True)
    ordinal = 0
    for frame, pages in data["frames"]:
        mem.update(frame)
        if frame.get("final_publication"):
            continue
        for page in pages:
            # Legacy page tails have trajectory credit only. Fresh data uses singleton Submit.
            labels = issued_targets(page[:1], data["origins"], data["excluded"])
            selected = bool(labels) and (
                positive_ordinals is None or ordinal in positive_ordinals
            )
            ordinal += bool(labels)
            if selected:
                s = mem.snapshot(w, frame)
                public = {p[0]: p[3] for p in s["ports"]}
                for rid, refs in labels:
                    if (
                        rid not in s["menu"]
                        or [public[r] for r in refs] != w.roles[rid]
                    ):
                        raise ValueError(
                            "positive target outside native pre-Submit domain"
                        )
                yield data["program_sha"], w, s, sorted(labels)
            clk = SimpleNamespace(run=frame["run"], epoch=frame["epoch"])
            for rid, refs, reply in page:
                mem.acknowledge(clk, rid, refs, reply)
                if reply[1] == 0:
                    mem.begin(reply[0], rid, refs)


def verified_members(path):
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read("manifest.json"))
        for m in meta["worlds"]:
            blob = z.read(f"{m['index']}.zst")
            if sha(blob) != m["sha"]:
                raise ValueError("corrupt training record")
            yield m, pickle.loads(zstd.decompress(blob))


def storage(a):
    volume = Path("/Volumes/Extreme SSD")
    if not os.path.ismount(volume):
        raise OSError("external SSD not mounted")
    if not a.out.resolve().is_relative_to(
        volume
    ) or not a.scratch.resolve().is_relative_to(volume):
        raise ValueError("all corpus writes require external storage")
    available = shutil.disk_usage(volume).free
    if available < a.reserve_gib * (1 << 30):
        raise OSError(f"storage reserve reached: {available} bytes free")
    return available


class Inventory:
    def __init__(self):
        self.totals = collections.Counter()
        self.programs = set()
        self.catalogs = set()
        self.families = collections.Counter()
        self.policies = collections.Counter()
        self.by_source = collections.Counter()
        self.by_family = collections.Counter()
        self.by_policy = collections.Counter()
        self.by_status = collections.Counter()
        self.verified_by_source = collections.Counter()
        self.allocated = self.elapsed = self.shards = 0

    def add(self, part, path):
        for w in part["worlds"]:
            if w["program"] in self.programs:
                raise ValueError("program generated twice")
            self.programs.add(w["program"])
            self.catalogs.add(w["catalog"])
            self.families[w["family"]] += 1
            self.policies[w["policy"]] += 1
            self.by_family[w["family"]] += w["standalone"]
            self.by_policy[w["policy"]] += w["standalone"]
            self.by_source.update(w["source_counts"])
            self.verified_by_source.update(w["standalone_by_source"])
            self.by_status.update({str(k): v for k, v in w["by_status"].items()})
            self.totals.update(
                {
                    k: w[k]
                    for k in (
                        "states",
                        "positive",
                        "issued",
                        "signed_ops",
                        "standalone",
                        "known_publications",
                        "named_requests",
                    )
                }
            )
        self.allocated += path.stat().st_blocks * 512
        self.elapsed += part["seconds"]
        self.shards += 1

    def report(self, a, new, started):
        t = self.totals
        report = dict(
            goal=1_000_000_000,
            run_until=a.goal,
            trajectory_positive=t["positive"],
            issued=t["issued"],
            standalone_from_page_start_verified=t["standalone"],
            unresolved_page_tail=t["positive"] - t["standalone"],
            different_state_named_positive=t["standalone"],
            positive_decision_states=t["states"],
            distinct_named_requests_within_program=t["named_requests"],
            signed_ops=t["signed_ops"],
            distinct_semantic_effects=None,
            observed_submission_publications=t["known_publications"],
            teacher_issued=self.by_source["teacher"],
            neural_issued=self.by_source["neural"],
            factorized_random_issued=self.by_source["random"],
            programs=len(self.programs),
            normalized_catalogs=len(self.catalogs),
            families=self.families,
            behavior=self.policies,
            standalone_by_family=self.by_family,
            standalone_by_behavior=self.by_policy,
            standalone_by_issuing_policy=self.verified_by_source,
            status_counts=self.by_status,
            trainable_share=t["standalone"] / t["issued"] if t["issued"] else None,
            allocated_shard_bytes=self.allocated,
            seconds=self.elapsed,
            new_standalone_this_invocation=new,
            shards=self.shards,
            wall_this_invocation=time.monotonic() - started,
            free_bytes=shutil.disk_usage(a.out).free,
        )
        temp = a.out / "progress.tmp"
        temp.write_text(json.dumps(report, indent=2))
        temp.replace(a.out / "progress.json")
        print(json.dumps(report), flush=True)


def audit_legacy(part, path):
    by_id = {m["index"]: m for m in part["worlds"]}
    for old, data in verified_members(path):
        m = by_id[old["index"]]
        pages = [p for _, batch in data["frames"] for p in batch]
        labels = sum(
            len(issued_targets(p[:1], data["origins"], data["excluded"])) for p in pages
        )
        names = {(r, refs) for p in pages for r, refs, _ in p}
        m.update(
            states=labels,
            standalone=labels,
            policy="teacher",
            source_counts={"teacher": m["issued"]},
            standalone_by_source={"teacher": labels},
            named_requests=len(names),
            by_status=collections.Counter(v[1] for p in pages for _, _, v in p),
            known_publications=sum(bool(p) for _, p in data["frames"]),
        )


def run(a):
    if a.page != 1 or min(a.goal, a.shard_worlds) <= 0:
        raise ValueError("invalid collection budget")
    storage(a)
    a.out.mkdir(parents=True, exist_ok=True)
    a.scratch.mkdir(parents=True, exist_ok=True)
    with (a.out / "writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        (a.out / "producer.pid").write_text(str(os.getpid()) + "\n")
        fixed = lock_splits(a.out, a.previous)
        torch.set_num_threads(1)
        from relational_cell import RelationalCell

        snap = torch.load(a.weights, map_location="cpu", weights_only=True)
        a.model = RelationalCell(snap["width"], snap["depth"])
        a.model.load_state_dict(snap["model"])
        a.model.eval()
        version = dict(
            version=VERSION,
            page=a.page,
            compiler=sha(a.compiler.read_bytes()),
            runtime=sha(a.runtime.read_bytes()),
            split=digest(fixed),
            model=sha(a.weights.read_bytes()),
            source=sha(Path(__file__).with_name("billion_cell_worlds.py").read_bytes()),
        )
        inventory = Inventory()
        for path in sorted(a.out.glob("shard-*.zip")):
            with zipfile.ZipFile(path) as z:
                part = json.loads(z.read("manifest.json"))
            if any(
                part["config"][k] != version[k]
                for k in ("version", "compiler", "runtime", "split")
            ):
                raise ValueError("incompatible native program, split or format")
            if part["config"].get("model", version["model"]) != version["model"]:
                raise ValueError("frozen collection policy changed")
            if part["config"]["page"] != 1:
                audit_legacy(part, path)
            elif any("standalone_by_source" not in w for w in part["worlds"]):
                audited = {
                    m["index"]: check_training_rows(
                        data, World(json.loads(data["program"]))
                    )["source"]
                    for m, data in verified_members(path)
                }
                for w in part["worlds"]:
                    w["standalone_by_source"] = audited[w["index"]]
            if any(
                r["index"] != len(inventory.programs) + i
                for i, r in enumerate(part["worlds"])
            ):
                raise ValueError("nonconsecutive shard coverage")
            inventory.add(part, path)
        started = time.monotonic()
        new = 0
        inventory.report(a, new, started)
        idx = len(inventory.programs)
        while inventory.totals["standalone"] < a.goal:
            if (a.out / "stop-after-shard").exists():
                return
            storage(a)
            tick = time.monotonic()
            rows = []
            part_path = a.out / "shard-partial.tmp"
            with zipfile.ZipFile(part_path, "w", compression=zipfile.ZIP_STORED) as z:
                for _ in range(a.shard_worlds):
                    storage(a)
                    blob, meta = collect(a, idx, fixed)
                    z.writestr(f"{idx}.zst", blob)
                    meta["sha"] = sha(blob)
                    rows.append(meta)
                    idx += 1
                    if (
                        inventory.totals["standalone"]
                        + sum(m["standalone"] for m in rows)
                        >= a.goal
                    ):
                        break
                part = dict(
                    config=version, seconds=time.monotonic() - tick, worlds=rows
                )
                z.writestr("manifest.json", json.dumps(part))
            with zipfile.ZipFile(part_path) as z:
                if z.testzip():
                    raise ValueError("failed archive CRC acceptance")
            destination = a.out / f"shard-{inventory.shards:08d}.zip"
            part_path.replace(destination)
            inventory.add(part, destination)
            new += sum(m["standalone"] for m in rows)
            inventory.report(a, new, started)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--previous", type=Path, required=True)
    p.add_argument("--runtime", type=Path, required=True)
    p.add_argument("--compiler", type=Path, required=True)
    p.add_argument("--goal", type=int, default=10**9)
    p.add_argument("--weights", type=Path, required=True)
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--shard-worlds", type=int, default=64)
    p.add_argument("--reserve-gib", type=int, default=24)
    run(p.parse_args())

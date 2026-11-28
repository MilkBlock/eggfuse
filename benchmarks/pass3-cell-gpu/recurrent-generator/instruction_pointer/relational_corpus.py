"""Freeze public observations, native positive targets and program-level splits before fitting."""

import gzip
import hashlib
import json
import os
import pickle
from collections import Counter, defaultdict
from pathlib import Path

from int_parameters import digest
from partner_index_worlds import args
from prefix_train import make
from scaling_pool import Pool


# The old native binding packet pickle uses the producer's __main__.PacketWorld.
class PacketWorld:
    pass


def directory(a):
    return a.out / "relational-foundation"


def compile_corpus(a):
    dst = directory(a)
    dst.mkdir(exist_ok=True)
    path = dst / "corpus.pkl.gz"
    if path.exists():
        raise FileExistsError(path)
    pool = Pool(a, make(a, "rel"))
    catalogs = {}
    groups = defaultdict(dict)

    def add(split, family, world, state, targets, program):
        if not hasattr(world, "_rel_catalogue"):
            cid = digest((world.prog["recipe"], world.layouts))
            world._rel_catalogue = cid
            if cid not in catalogs:
                catalogs[cid] = (world.prog, world.layouts, world.roles)
        cid = world._rel_catalogue
        key = (program, cid, digest(state))
        table = groups[split]
        if key not in table:
            table[key] = (cid, state, set(), family)
        table[key][2].update(targets)

    # Stream each verified archive once rather than re-reading it per decision.
    manifest = a.out / "full-ce-scaling/archive.jsonl"
    for line in manifest.read_text().splitlines():
        item = json.loads(line)
        loc = item["path"]
        if (
            hashlib.sha256((pool.arch.root / loc).read_bytes()).hexdigest()
            != item["sha"]
        ):
            raise ValueError(f"archive fingerprint changed: {loc}")
        recorded = {
            (i, phase): (sh, count) for i, phase, sh, count, _ in item["states"]
        }
        actual = pool.arch.rows(loc)
        if actual.keys() != recorded.keys():
            raise ValueError(loc)
        for key, (world, state, targets, _) in actual.items():
            if (digest(state), len(targets)) != recorded[key]:
                raise ValueError((loc, key))
            add("train", Path(loc).parts[0], world, state, targets, item["program"])
    egg_paths = {
        Path(a.data, name, "program.json").resolve()
        for name in ("fact", "loopfact", "sum-divisors")
    }
    for key, (world, state, targets) in pool.base.items():
        is_egg = (world.dir / "program.json").resolve() in egg_paths or len(
            world.roles
        ) >= 500
        add(
            "validation" if is_egg else "train",
            "eggcc" if is_egg else pool.records[key],
            world,
            state,
            targets,
            key[0],
        )
    for key, world, state, targets in pool.val:
        add(
            "validation",
            "eggcc" if len(world.roles) >= 500 else "foundation-held-program",
            world,
            state,
            targets,
            key[0],
        )
    binding_file = (
        Path(os.environ["ARTIFACT_ROOT"]) / "architecture-binding-v1/native-packets.pkl"
    )
    packets = pickle.loads(binding_file.read_bytes())
    for split, items in packets.items():
        for name, world, state, targets in items:
            layout = name.split("-")[1]
            state = dict(
                state,
                ports=[(*r[:4], tuple(map(int, r[4])), *r[5:]) for r in state["ports"]],
            )
            add(
                "train" if split == "train" else "binding_test",
                "binding-" + layout,
                world,
                state,
                targets,
                digest(world.prog),
            )
    # Strong program isolation; different numeric instances can still share a wiring family.
    program_sets = {k: {r[0] for r in t} for k, t in groups.items()}
    for k, p in program_sets.items():
        for other, q in program_sets.items():
            if k != other and p & q:
                raise ValueError(f"program overlap {k} {other}: {len(p & q)}")
    registry = {}
    rows = {}
    for split, table in groups.items():
        rows[split] = []
        counts = Counter()
        families = Counter()
        effects = set()
        for key, (cid, s, ts, family) in sorted(table.items()):
            labels = sorted(ts)
            layouts = catalogs[cid][1]
            families[family] += 1
            for tid, refs in labels:
                counts[f"parents_{len(refs)}"] += 1
                counts["higher" if len(layouts[tid]) > 1 else "primitive"] += 1
            effects.update(
                (key, e)
                for t, e in pool.effects.get((key[0], key[2]), {}).items()
                if t in ts
            )
            rows[split].append((key, cid, s, labels, family))
        registry[split] = dict(
            states=len(table),
            programs=len(program_sets[split]),
            families=families,
            named_targets=sum(len(r[3]) for r in rows[split]),
            known_effects=len(effects),
            by_target=counts,
            keys_sha=digest(sorted(table)),
        )
    if not registry["train"]["by_target"].get("higher"):
        raise ValueError("missing verified Higher targets")
    temp = path.with_suffix(".tmp")
    with gzip.open(temp, "wb", compresslevel=1) as f:
        pickle.dump((catalogs, rows), f, protocol=5)
    temp.replace(path)
    registry["archive_sha"] = pool.catalogue_digest
    registry["native_test"] = ["shared-polynomial", "crossed-difference"]
    registry["binding_packet_sha"] = hashlib.sha256(
        binding_file.read_bytes()
    ).hexdigest()
    (dst / "split.json").write_text(json.dumps(registry, indent=2))
    print(json.dumps(registry), flush=True)


if __name__ == "__main__":
    compile_corpus(args())

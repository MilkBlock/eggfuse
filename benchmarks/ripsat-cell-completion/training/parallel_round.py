"""Use worker-local Native worlds and shared, immutable weights for each update."""

import argparse
import hashlib
import fcntl
from tempfile import TemporaryDirectory
import os
import math
import sys
import json
import pickle
import subprocess
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parent))
from round_train import (
    LIB,
    SEED,
    compile_row,
    batch_loss,
    corpus,
    model,
    random,
    selected_batches,
    torch,
    validate_replay,
    world,
    WorldRequest,
    evaluate,
)
from snapshot_student_trial import bench
import numpy as np


SEED = int(os.environ.get("CEM_TRAIN_SEED", SEED))
WIDTH = int(os.environ.get("CEM_TRAIN_WIDTH", 416))
FCD = os.environ.get("CEM_TRAIN_FCD", "1") == "1"


def bind(net, matrix):
    at = 0
    for p in net.parameters():
        end = at + p.numel()
        p.data = matrix[at:end].view_as(p)
        at = end
    assert at == len(matrix)


def sample(net, job, size):
    from exploration_rloo import rollout
    from dataclasses import replace

    jobs = [replace(job, seed=job.seed + j) for j in range(size)]
    os.environ["CEM_STRICT_PREFIX_PAID"] = str(
        len(job.prefix.open()["tape"]) if job.prefix else 0
    )
    rows = rollout(
        net, jobs, version="frozen", native_library=LIB, event_mode="unified_query"
    )
    return jobs, rows


def prepare_replay(net, jobs, rows):
    rewards = [r["reward"]["ticks"] for r in rows]
    groups = {}
    for j, r in enumerate(rows):
        groups.setdefault(json.dumps(r["choices"]), []).append(j)
    prepared = {}
    for identity, ids in groups.items():
        j = ids[0]
        row = rows[j]
        cut = row["suffix_offset"]
        checked = world(net, jobs[j], row["choices"][cut:])
        for k in ids:
            validate_replay(rows[k], checked)
            if k != j:
                torch.testing.assert_close(
                    rows[k]["lp"], row["lp"], atol=2e-5, rtol=1e-5
                )
        prepared[identity] = (
            compile_row(checked),
            row["lp"].tolist(),
            cut,
            [rewards[k] for k in ids],
        )
    actions = [
        hashlib.sha256(
            json.dumps(r["choices"], separators=(",", ":")).encode()
        ).hexdigest()
        for r in rows
    ]
    return prepared, actions, sum(r["reward"]["effective"] for r in rows)


def replay(net, shards):
    unique = {}
    actions = []
    effective = 0
    for prepared, hashes, added in shards:
        actions.extend(hashes)
        effective += added
        for identity, (plan, lp, cut, ticks) in prepared.items():
            if identity in unique:
                previous_plan, previous_lp, previous_cut, previous_ticks = unique[
                    identity
                ]
                if previous_cut != cut or previous_plan != plan:
                    raise ValueError(
                        "inconsistent Native witnesses for identical sibling actions"
                    )
                if len(previous_lp) != len(lp) or not all(
                    math.isclose(a, b, abs_tol=2e-5, rel_tol=1e-5)
                    for a, b in zip(previous_lp, lp)
                ):
                    raise ValueError(
                        "duplicate trajectory behavior probability mismatch"
                    )
                previous_ticks.extend(ticks)
            else:
                unique[identity] = (plan, lp, cut, ticks.copy())
    total = sum(sum(ticks) for _, _, _, ticks in unique.values())
    assert len(actions) == 8
    avg = total / 8
    plans, expected, weights = [], [], []
    for plan, lp, cut, ticks in unique.values():
        advantage = sum((tick - avg) * 8 / 7000 for tick in ticks) / 32
        weights.append([0.0] * cut + [advantage] * (len(lp) - cut))
        plans.append(plan)
        expected.append(torch.tensor(lp))
    if any(any(w) for w in weights):
        loss, lp = batch_loss(net, plans, weights, 2.0, "cpu")
        loss.backward()
    else:
        with torch.no_grad():
            _, lp = batch_loss(net, plans, weights, 2.0, "cpu")
    obs = torch.cat(expected)
    actual = lp.detach()
    torch.testing.assert_close(actual, obs, atol=2e-5, rtol=1e-5)
    return dict(
        ticks=total,
        effective=effective,
        worlds=len(actions),
        actions=actions,
        error=float((actual - obs).abs().max()),
    )


def worker(folder, lane, lanes):
    writer = sys.stdout.buffer
    sys.stdout = sys.stderr
    torch.set_num_threads(1)
    net = model(WIDTH, SEED)
    with (folder / "teacher.pkl").open("rb") as f:
        entries = pickle.load(f)
    flat = torch.from_numpy(
        np.memmap(folder / "weights.bin", dtype="float32", mode="r+")
    )
    leader = lane % (lanes // 4) == 0
    if leader:
        grad = torch.from_numpy(
            np.memmap(folder / f"grad-{lane}.bin", dtype="float32", mode="r+")
        )
    bind(net, flat)
    while True:
        try:
            cmd, arg = pickle.load(sys.stdin.buffer)
        except EOFError:
            return
        try:
            net.zero_grad(set_to_none=True)
            if cmd == "ping":
                result = {}
            elif cmd == "eval":
                os.environ["CEM_STRICT_PREFIX_PAID"] = "0"
                result = []
                first, stop = arg
                while first < stop:
                    program, offset = divmod(first, 32)
                    count = min(32 - offset, stop - first)
                    result.extend(
                        evaluate(
                            net.eval(),
                            LIB,
                            count,
                            programs=[program],
                            first_seed=7600 + offset,
                        )["worlds"]
                    )
                    first += count
            elif cmd in ("rl", "sample"):
                idx, seed, restored, size = arg
                src = entries[idx][0]
                job = WorldRequest(
                    src.program,
                    src.initial,
                    seed,
                    bake=True,
                    trace_public=True,
                    prefix=src.prefix if restored else None,
                    behavior_temperature=2.0,
                )
                jobs, rows = sample(net, job, size)
                prepared = prepare_replay(net, jobs, rows)
                if cmd == "rl":
                    result = replay(net, [prepared])
                elif leader:
                    result = None  # Keep the leader's witness bundle local.
                else:
                    result = prepared
            elif cmd == "replay":
                result = replay(net, [prepared, *arg])
                prepared = None
            elif cmd == "ce":
                weights = []
                plans = []
                for idx, n in arg:
                    _, _, plan, cut = entries[idx]
                    plans.append(plan)
                    weights.append(
                        [
                            1 / 256 if cut <= j < cut + n else 0.0
                            for j in range(len(plan[4]))
                        ]
                    )
                if plans:
                    loss, _ = batch_loss(net, plans, weights, 1.0, "cpu")
                    loss.backward()
                result = {"actions": sum(n for _, n in arg)}
            else:
                raise ValueError(cmd)
            if cmd in ("ce", "rl", "replay"):
                at = 0
                for p in net.parameters():
                    slot = grad[at : at + p.numel()]
                    if p.grad is None:
                        slot.zero_()
                    else:
                        slot.copy_(p.grad.detach().flatten())
                    at += p.numel()
            response = True, result
        except Exception:
            response = False, traceback.format_exc()
        pickle.dump(response, writer, protocol=pickle.HIGHEST_PROTOCOL)
        writer.flush()


def main(folder, rounds, lanes=8):
    folder.mkdir(exist_ok=True, parents=True)
    with (folder / ".training.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with TemporaryDirectory(dir=folder, prefix=".workers-") as scratch:
            train(folder, Path(scratch), rounds, lanes)


def split_rollouts(pool, children, rpc, args):
    """Return lanes in seed order, independent of their completion order."""
    lanes = len(children)
    parts = lanes // 4
    samples = {}
    for group, (idx, seed, restored) in enumerate(args):
        for part in range(parts):
            start = 8 * part // parts
            size = 8 * (part + 1) // parts - start
            lane = group * parts + part
            job = (idx, seed + start, restored, size)
            samples[pool.submit(rpc, children[lane], ("sample", job))] = lane
    bundles = [None] * lanes
    finished = [0] * 4
    replays = [None] * 4
    for future in as_completed(samples):
        lane = samples[future]
        group = lane // parts
        bundles[lane] = future.result()
        finished[group] += 1
        if finished[group] == parts:
            leader = group * parts
            replays[group] = pool.submit(
                rpc, children[leader], ("replay", bundles[leader + 1 : leader + parts])
            )
    return [f.result() for f in replays]


def train(folder, scratch, rounds, lanes):
    if lanes not in (4, 8, 12, 16):
        raise ValueError("expected 4, 8, 12 or 16 workers")
    torch.set_num_threads(1)
    cpu = model(WIDTH, SEED)
    params = list(cpu.parameters())
    vec = torch.nn.utils.parameters_to_vector(params).detach()
    n = len(vec)
    shared = torch.from_numpy(
        np.memmap(scratch / "weights.bin", dtype="float32", mode="w+", shape=(n,))
    )
    shared.copy_(vec)
    bind(cpu, shared)
    grads = [
        torch.from_numpy(
            np.memmap(scratch / f"grad-{k}.bin", dtype="float32", mode="w+", shape=(n,))
        )
        for k in range(0, lanes, lanes // 4)
    ]
    opt = torch.optim.AdamW(params, lr=1e-5, weight_decay=0)
    ck = folder / "working.pt"
    prev = 0
    if ck.exists():
        c = torch.load(ck, map_location="cpu", weights_only=False)
        prev = c["round"]
        cpu.load_state_dict(c["model"])
        opt.load_state_dict(c["optimizer"])
    asd_bank = os.environ.get("CEM_ASD_BANK")
    if FCD and not asd_bank:
        entries = corpus(cpu)
    else:
        from round_train import prefix_jobs
        entries = [(job, None, None, 0) for job in prefix_jobs()]
    rollout_entries = entries
    ce_entries = rollout_entries
    if asd_bank:
        if not FCD or os.environ.get("CEM_BAKE_MEMBERS") != "off":
            raise ValueError("ASD arm requires CE enabled and the original no-BAKE ABI")
        from neural_bake.teacher import verified_asd_entries
        ce_entries = verified_asd_entries(cpu, asd_bank, rollout_entries)
        entries = rollout_entries + ce_entries
    higher_entries = []
    if os.environ.get("CEM_HIGHER_TEACHER_DIR"):
        from neural_bake.teacher import verified_higher_entries
        higher_entries = verified_higher_entries(cpu)
        entries = rollout_entries + higher_entries
    ids = {id(e): i for i, e in enumerate(entries)}
    with (scratch / "teacher.pkl").open("wb") as f:
        pickle.dump(entries, f, protocol=5)
    children = [
        subprocess.Popen(
            [
                str(Path(__file__).with_name("run")),
                os.environ.get("CEM_WORKER_ENTRY",__file__),
                "worker",
                str(scratch),
                str(k),
                str(lanes),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        for k in range(lanes)
    ]

    def rpc(child, msg):
        pickle.dump(msg, child.stdin, protocol=pickle.HIGHEST_PROTOCOL)
        child.stdin.flush()
        ok, res = pickle.load(child.stdout)
        if not ok:
            raise RuntimeError(res)
        return res

    with ThreadPoolExecutor(lanes) as pool:

        def send(cmd, args):
            return list(pool.map(rpc, children, [(cmd, arg) for arg in args]))

        def panel():
            start = monotonic()
            total = len(bench.PROGRAMS) * 32
            bounds = [
                (total * k // lanes, total * (k + 1) // lanes) for k in range(lanes)
            ]
            shards = send("eval", bounds)
            return dict(
                worlds=[w for shard in shards for w in shard],
                seconds=monotonic() - start,
            )

        leaders = children[:: lanes // 4]
        group_grads = grads

        def update():
            combined = group_grads[0] + group_grads[1]
            for grad in group_grads[2:]:
                combined.add_(grad)
            length = combined.norm()
            if not torch.isfinite(length):
                raise ValueError("Nonfinite gradient")
            if length == 0:
                return 0
            combined.mul_((1 / (length + 1e-6)).clamp(max=1))
            at = 0
            for p in params:
                p.grad = combined[at : at + p.numel()].view_as(p)
                at += p.numel()
            opt.step()
            return 1

        try:
            send("ping", [0] * lanes)
            for number in range(prev + 1, rounds + 1):
                t = monotonic()
                before = panel()
                t1 = monotonic()
                count = 0
                base_batches = selected_batches(ce_entries, random.Random(SEED + number))
                if higher_entries:
                    higher_batches = selected_batches(higher_entries, random.Random(SEED + number))
                for index, batch in enumerate(base_batches if FCD else ()):
                    if higher_entries and index in (7, 15):
                        batch = next(higher_batches)
                    parts = [
                        [(ids[id(e)], n) for e, n in batch[k::4]] for k in range(4)
                    ]
                    count += sum(
                        r["actions"]
                        for r in pool.map(
                            rpc, leaders, [("ce", part) for part in parts]
                        )
                    )
                    update()
                assert count == (4096 if FCD else 0)
                t2 = monotonic()
                ce = panel()
                t3 = monotonic()
                err = 0.0
                rlupdates = 0
                ticks = 0
                eff = 0
                worlds = 0
                action_hash = hashlib.sha256()
                for step in range(32):
                    rng = random.Random(SEED * 1000000 + number * 128 + step)
                    args = [
                        (
                            rng.randrange(len(rollout_entries)),
                            SEED * 100000 + number * 1024 + step * 32 + k * 8,
                            bool(k % 2),
                        )
                        for k in range(4)
                    ]
                    if lanes == 4:
                        rr = send("rl", [(*arg, 8) for arg in args])
                    else:
                        rr = split_rollouts(pool, children, rpc, args)
                    rlupdates += update()
                    for r in rr:
                        action_hash.update("".join(r["actions"]).encode())
                        err = max(err, r["error"])
                        ticks += r["ticks"]
                        eff += r["effective"]
                        worlds += r["worlds"]
                assert worlds == 1024
                t4 = monotonic()
                after = panel()
                t5 = monotonic()
                data = dict(
                    action_sha256=action_hash.hexdigest(),
                    workers=lanes,
                    round=number,
                    params=n,
                    seed=SEED,
                    seconds=t5 - t,
                    clock=dict(
                        before_eval=t1 - t,
                        ce=t2 - t1,
                        ce_eval=t3 - t2,
                        rl=t4 - t3,
                        rl_eval=t5 - t4,
                    ),
                    ce_actions=count,
                    rl_worlds=worlds,
                    rl_updates=rlupdates,
                    training_ticks=ticks,
                    training_effective=eff,
                    logp_error=err,
                    before=before,
                    after_ce=ce,
                    after_rl=after,
                )
                dest = folder / f"round-{number:02d}.json"
                dest.write_text(json.dumps(data))
                tmp = ck.with_suffix(".partial")
                torch.save(
                    dict(
                        round=number, model=cpu.state_dict(), optimizer=opt.state_dict()
                    ),
                    tmp,
                )
                tmp.replace(ck)
                if not os.environ.get("CEM_COMPACT_ARCHIVE"):
                    os.link(ck, folder / f"working-{number:02d}.pt")
                elif number in (16, 64, 128, 256):
                    import shutil
                    shutil.copyfile(ck, folder / f"working-{number:02d}.pt")
                print(
                    number,
                    round(t5 - t, 3),
                    data["clock"],
                    sum(w["regions"] for w in after["worlds"]),
                    flush=True,
                )
        finally:
            for c in children:
                c.stdin.close()
            for c in children:
                c.wait()


if __name__ == "__main__":
    if sys.argv[1:2] == ["worker"]:
        worker(Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("folder", type=Path)
        parser.add_argument(
            "rounds", type=int, help="Last round to complete, inclusive"
        )
        parser.add_argument(
            "workers", type=int, nargs="?", default=8, choices=(4, 8, 12, 16)
        )
        args = parser.parse_args()
        main(args.folder, args.rounds, args.workers)

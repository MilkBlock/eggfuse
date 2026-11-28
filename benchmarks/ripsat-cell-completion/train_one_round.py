"""Single-ruleset Next Cell CE on the public initial frame of the Depth-1 release."""

import argparse
import hashlib
import json
import os
import random
from pathlib import Path
import subprocess
import time
from collections import Counter

import torch
from torch import nn
from torch.nn import functional as F

from corpus_reader import worlds


def encode(frame):
    fields = {(p["token"], p["op"], v): vals for p, v, vals in frame["observed_fields"]}
    rows, refs = [], []
    for addr, port in frame["updates"]:
        ref = (addr["token"], addr["op"], port["version"])
        vals = fields[ref]
        # Independent identity encoding per public field. No cross-Cell comparisons.
        ids = [
            int.from_bytes(
                hashlib.blake2s(json.dumps(x).encode(), digest_size=4).digest(),
                "little",
            )
            % 510
            + 1
            for x in vals
        ]
        rows.append([port["table"] + 1, *ids, *([0] * (3 - len(ids)))])
        refs.append(ref)
    return rows, refs


def targets(world, refs, sizes):
    gains = dict(world["credit"]["origins"])
    labels = []
    for r in world["requests"]:
        if not gains[r["token"]]:
            continue
        indices = [
            refs.index((p["address"]["token"], p["address"]["op"], p["version"]))
            for p in r["parents"]
        ]
        if r["run"] != 1 or len(indices) != sizes[r["rule"]]:
            raise ValueError("not an initial-window target of the fixed recipe")
        labels.append((r["rule"], indices[0], indices[1] if len(indices) == 2 else -1))
    if len(labels) != len(set(labels)):
        raise ValueError("repeated productive target in a single initial window")
    return labels


class Pointer(nn.Module):
    def __init__(self, tables, rules):
        super().__init__()
        self.table = nn.Embedding(tables + 1, 32, padding_idx=0)
        self.field = nn.Embedding(512, 8, padding_idx=0)
        self.embed = nn.Linear(56, 32)
        self.encoder = nn.TransformerEncoderLayer(
            32, 4, 64, dropout=0, batch_first=True
        )
        self.choose = nn.Linear(32, rules)
        self.role = nn.Embedding(rules, 32)
        self.first = nn.Linear(32, 32)
        self.next = nn.Linear(64, 32)
        self.key = nn.Linear(32, 32)

    def memory(self, x, depth=1):
        valid = x[:, :, 0] != 0
        h = self.embed(
            torch.cat((self.table(x[:, :, 0]), self.field(x[:, :, 1:]).flatten(2)), 2)
        )
        for _ in range(depth):
            h = self.encoder(h, src_key_padding_mask=~valid)
        pool = (h * valid[:, :, None]).sum(1) / valid.sum(1, keepdim=True)
        return h, self.key(h), valid, pool, self.choose(pool)

    def pointer(self, context, keys, valid):
        return (
            (keys * context[:, None])
            .sum(-1)
            .div(32**0.5)
            .masked_fill(~valid, -torch.inf)
        )

    def loss(self, batch, depth=1):
        rows, labels = zip(*batch)
        x = tensor_rows(rows)
        h, k, m, p, logits = self.memory(x, depth)
        labels = torch.tensor([(i, *l) for i, ls in enumerate(labels) for l in ls])
        i, r, a, b = labels.T
        q = self.first(p[i] + self.role(r)).tanh()
        value = F.cross_entropy(logits[i], r, reduction="sum")
        value = value + F.cross_entropy(self.pointer(q, k[i], m[i]), a, reduction="sum")
        active = b >= 0
        q2 = self.next(torch.cat((q[active], h[i[active], a[active]]), 1)).tanh()
        value = value + F.cross_entropy(
            self.pointer(q2, k[i[active]], m[i[active]]), b[active], reduction="sum"
        )
        return value / len(i), len(i)


def tensor_rows(rows):
    n = max(map(len, rows))
    return torch.tensor([r + [[0] * 4] * (n - len(r)) for r in rows])


@torch.no_grad()
def generate(model, frames, out, sizes, policy, seed, budget=32):
    gen = torch.Generator().manual_seed(seed)
    rows_written = 0
    with out.open("w") as f:
        for uid, frame in frames:
            start = time.perf_counter()
            rows, refs = encode(frame)
            n = len(rows)
            if policy == "neural":
                h, k, m, p, logits = model.memory(tensor_rows([rows]))
                r = torch.multinomial(logits[0].softmax(0), budget, True, generator=gen)
                q = model.first(p + model.role(r)).tanh()
                score = model.pointer(q, k, m)
                a = torch.multinomial(score.softmax(1), 1, generator=gen).flatten()
                active = torch.tensor([sizes[v] == 2 for v in r.tolist()])
                b = torch.zeros_like(a)
                if active.any():
                    q2 = model.next(torch.cat((q[active], h[0, a[active]]), 1)).tanh()
                    b[active] = torch.multinomial(
                        model.pointer(q2, k, m).softmax(1), 1, generator=gen
                    ).flatten()
            else:
                r = torch.randint(len(sizes), (budget,), generator=gen)
                a, b = torch.randint(n, (2, budget), generator=gen)
            requests = []
            for i, (rule, v, u) in enumerate(zip(r.tolist(), a.tolist(), b.tolist())):
                ptrs = [refs[v]] if sizes[rule] == 1 else [refs[v], refs[u]]
                parents = [
                    dict(address=dict(token=t, op=o), version=version)
                    for t, o, version in ptrs
                ]
                requests.append(dict(rule=rule, token=i + 1, run=1, parents=parents))
            f.write(
                json.dumps(
                    dict(
                        input_id=uid,
                        requests=requests,
                        generation_s=time.perf_counter() - start,
                    )
                )
                + "\n"
            )
            rows_written += 1
    return rows_written


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("corpus", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--exposure", type=int, default=500000)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument(
        "--swan-script",
        type=Path,
        required=True,
        help="research checkout's cell_dashboard.py",
    )
    parser.add_argument(
        "--swan-python",
        type=Path,
        default=Path.home() / ".local/share/cell-tracking/venv/bin/python",
    )
    parser.add_argument(
        "--depths", nargs="+", type=int, choices=(1, 2, 4, 8), default=[1]
    )
    a = parser.parse_args()
    cycle_rng = random.Random(a.seed)
    cycle = list(a.depths)
    depth_tokens = Counter()
    a.out.mkdir(parents=True, exist_ok=False)
    torch.manual_seed(a.seed)
    torch.set_num_threads(2)
    program = json.loads((a.corpus / "recipe/program.json").read_text())["source_core"]
    sizes = [len(rule["body"]) for rule in program["rulesets"][0]["rules"]]
    if set(sizes) != {1, 2}:
        raise ValueError("expected the single purified recipe")
    model = Pointer(len(program["tables"]), len(sizes))
    opt = torch.optim.AdamW(model.parameters(), lr=0.001)
    total = sum(p.numel() for p in model.parameters())
    journal = (a.out / "live.jsonl").open("w", buffering=1)
    if not a.swan_script.is_file():
        raise FileNotFoundError(a.swan_script)
    dashboard = subprocess.Popen(
        [
            a.swan_python,
            a.swan_script,
            "journal",
            "--path",
            (a.out / "live.jsonl").resolve(),
            "--logdir",
            os.environ.get(
                "CELL_SWANLOG", "/Volumes/EggFuseWorkspace/CellFoundation/SwanLab"
            ),
        ]
    )

    def log(x):
        print(json.dumps(x), file=journal, flush=True)

    weights = a.out / "weights.pt"
    log(
        dict(
            kind="config",
            model="depth1-transformer-pointer",
            registered=total,
            pid=os.getpid(),
            training_seed=a.seed,
            git=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            data_version=a.corpus.name,
            checkpoint=str(weights),
            exposure_goal=a.exposure,
            batch_states=64,
            lr=0.001,
            width=32,
            layers=1,
            training_depths=a.depths,
            objective="sum of full token field NLL",
            source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        )
    )
    started = time.perf_counter()
    valid = []
    for w in worlds(a.corpus, "validation"):
        feat, refs = encode(w["frames"][0])
        labels = targets(w, refs, sizes)
        if labels:
            valid.append((feat, labels))
    seen = n = steps = 0
    sums = Counter()
    batch = []
    for w in worlds(a.corpus):
        feat, refs = encode(w["frames"][0])
        labels = targets(w, refs, sizes)
        if not labels:
            continue
        batch.append((feat, labels))
        if len(batch) < 64:
            continue
        s = time.perf_counter()
        opt.zero_grad(set_to_none=True)
        if steps % len(cycle) == 0:
            cycle_rng.shuffle(cycle)
        depth = cycle[steps % len(cycle)]
        loss, count = model.loss(batch, depth)
        depth_tokens[depth] += count
        fwd = time.perf_counter() - s
        s = time.perf_counter()
        loss.backward()
        back = time.perf_counter() - s
        norm = nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        s = time.perf_counter()
        opt.step()
        opt_s = time.perf_counter() - s
        sums.update(
            forward=fwd,
            backward=back,
            optimizer=opt_s,
            ce=float(loss.detach()) * count,
            tokens=count,
        )
        prev = n
        n += count
        steps += 1
        seen += len(batch)
        batch.clear()
        if prev // 10000 < n // 10000 or n >= a.exposure or steps == 1:
            with torch.no_grad():
                validation = {}
                for d in a.depths:
                    vs = [
                        model.loss(valid[i : i + 32], d)
                        for i in range(0, len(valid), 32)
                    ]
                    validation[d] = sum(float(v) * k for v, k in vs) / sum(
                        k for v, k in vs
                    )
                val = sum(validation.values()) / len(validation)
            elapsed = time.perf_counter() - started
            metrics = dict(
                train_ce=sums["ce"] / sums["tokens"],
                validation_ce=val,
                lr=0.001,
                gradient_norm=float(norm),
                parameters_connected=sum(
                    p.numel() for p in model.parameters() if p.grad is not None
                ),
                training_states=seen,
                unique_full_targets=n,
                optimizer_steps=steps,
                exposures=n,
                training_seconds=elapsed,
                tokens_per_second=n / elapsed,
                forward_seconds=sums["forward"],
                backward_seconds=sums["backward"],
                optimizer_seconds=sums["optimizer"],
            )
            metrics.update({f"validation_ce_d{d}": v for d, v in validation.items()})
            log(dict(kind="metrics", step=n, metrics=metrics))
            sums.clear()
            if prev // 100000 < n // 100000 or n >= a.exposure:
                torch.save(model.state_dict(), a.out / f"weights-{n}.pt")
        if n >= a.exposure:
            break
    if n < a.exposure:
        raise RuntimeError("insufficient real distinct exposures")
    torch.save(model.state_dict(), weights)
    frames = [(w["input_id"], w["frames"][0]) for w in worlds(a.corpus, "test")]
    model.eval()
    for policy in ["neural", "uniform"]:
        for seed in [193, 307]:
            generate(
                model, frames, a.out / f"{policy}-{seed}.jsonl", sizes, policy, seed
            )
    (a.out / "training.json").write_text(
        json.dumps(
            dict(
                parameters=total,
                depth_exposures=depth_tokens,
                states=seen,
                exposure=n,
                steps=steps,
                seconds=elapsed,
                metrics=metrics,
            ),
            indent=2,
        )
    )
    log(dict(kind="finish"))
    if dashboard.wait(timeout=120):
        raise RuntimeError("local SwanLab export failed")


if __name__ == "__main__":
    main()

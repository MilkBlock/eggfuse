"""Paired real tapes, +1 duplicate issuance, read the next published snapshot."""

import argparse
import json
from pathlib import Path

import torch

from corpus_reader import worlds
from native_receiver import receiver
from train_one_round import Pointer, encode, tensor_rows, generate
import tempfile


def materialize(frames):
    ports, fields = {}, {}
    for f in frames:
        for addr in f["retired"]:
            key = (addr["token"], addr["op"])
            ports.pop(key, None)
            fields.pop(key, None)
        for addr, state in f["updates"]:
            ports[addr["token"], addr["op"]] = [addr, state]
        for addr, version, value in f["observed_fields"]:
            fields[addr["token"], addr["op"]] = [addr, version, value]
    return dict(
        frames[-1], updates=list(ports.values()), observed_fields=list(fields.values())
    )


@torch.inference_mode()
def main():
    p = argparse.ArgumentParser()
    for name in ("corpus", "root", "baseline", "worker"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    core = json.loads((a.corpus / "recipe/program.json").read_bytes())["source_core"]
    sizes = [len(r["body"]) for r in core["rulesets"][0]["rules"]]
    model = Pointer(len(core["tables"]), len(sizes)).eval()
    model.load_state_dict(torch.load(a.baseline / "weights.pt", weights_only=True))
    entries = {e["uid"]: e for e in json.loads((a.root / "public.json").read_bytes())}
    data = list(worlds(a.corpus, "test"))
    torch.set_num_threads(2)
    with tempfile.TemporaryDirectory() as td:
        for seed in (193, 307):
            tmp = Path(td) / "out.jsonl"
            generate(
                model,
                [(w["input_id"], w["frames"][0]) for w in data],
                tmp,
                sizes,
                "neural",
                seed,
            )
            for q, r in zip(
                tmp.read_text().splitlines(),
                (a.baseline / f"neural-{seed}.jsonl").read_text().splitlines(),
                strict=True,
            ):
                if json.loads(q)["requests"] != json.loads(r)["requests"]:
                    raise ValueError("original generation changed")
    results = []
    with receiver(a.worker, a.corpus / "recipe/program.json") as (run, frames):
        for w in data:
            gains = dict(w["credit"]["origins"])
            first = next((r for r in w["requests"] if gains[r["token"]]), None)
            if first is None:
                continue
            variants = (
                [dict(first, token=1)],
                [dict(first, token=1), dict(first, token=2)],
            )
            outputs = []
            for requests in variants:
                q = run(entries[w["input_id"]]["initial"], requests)
                tape = [json.loads(l) for l in frames.read_text().splitlines()]
                f = materialize(tape)
                rows, refs = encode(dict(f, issued=requests, response=q["counts"]))
                tensors = model.memory(tensor_rows([rows]))
                outputs.append((q, refs, rows, tensors))
            (q1, refs1, x1, m1), (q2, refs2, x2, m2) = outputs
            if (
                q1["final"] != q2["final"]
                or x1 != x2
                or refs1 != refs2
                or not all(torch.equal(v, z) for v, z in zip(m1, m2))
            ):
                raise ValueError(
                    "repeated certificate affected observed state or readout"
                )
            results.append(
                dict(
                    uid=w["input_id"],
                    extra_native_duplicates=q2["counts"]["duplicates"]
                    - q1["counts"]["duplicates"],
                )
            )
    (a.root / "actual-repeat-probe.json").write_text(
        json.dumps(dict(pairs=results, reproduced_original_requests=2 * 128 * 32))
        + "\n"
    )
    print(len(results), sum(x["extra_native_duplicates"] for x in results))


if __name__ == "__main__":
    main()

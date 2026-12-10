"""Compare complete training runs, including per-world receipts and optimizer state."""

import argparse
import hashlib
import json
import statistics
from pathlib import Path


def file_digest(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


def audit(reference, candidate, rounds):
    elapsed = []
    checksums = []
    compared_worlds = 0
    compared_samples = 0
    for number in range(1, rounds + 1):
        name = f"round-{number:02d}.json"
        baseline, result = [
            json.loads((p / name).read_text()) for p in (reference, candidate)
        ]
        for field in (
            "params",
            "seed",
            "round",
            "ce_actions",
            "rl_worlds",
            "rl_updates",
            "training_effective",
            "training_ticks",
            "action_sha256",
        ):
            if baseline[field] != result[field]:
                raise ValueError(f"{name} disagrees on {field}")
        compared_samples += baseline["rl_worlds"]
        for phase in ("before", "after_ce", "after_rl"):
            worlds = result[phase]["worlds"]
            if baseline[phase]["worlds"] != worlds or len(worlds) != 128:
                raise ValueError(f"{name} has different or incomplete {phase} results")
            compared_worlds += len(worlds)
        checkpoint = f"working-{number:02d}.pt"
        digest = file_digest(reference / checkpoint)
        if digest != file_digest(candidate / checkpoint):
            raise ValueError(f"checkpoint bytes differ at round {number}")
        checksums.append(digest)
        elapsed.append((baseline["seconds"], result["seconds"]))
    original, optimized = zip(*elapsed)
    return dict(
        rounds=rounds,
        sampled_trajectories=compared_samples,
        checked_worlds=compared_worlds,
        reference_seconds=sum(original),
        candidate_seconds=sum(optimized),
        speedup=sum(original) / sum(optimized),
        median_seconds=statistics.median(optimized),
        working_sha256=checksums,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--rounds", type=int, default=16)
    args = parser.parse_args()
    print(json.dumps(audit(args.reference, args.candidate, args.rounds), indent=2))

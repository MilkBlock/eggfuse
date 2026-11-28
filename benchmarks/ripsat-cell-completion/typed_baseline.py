"""Reference sampler: uniformly choose a statically constructible rule, then typed parents."""

import argparse
from collections import defaultdict
import json
import random
import time
from pathlib import Path

from corpus_reader import worlds


def generate(corpus, out):
    core = json.loads((corpus / "recipe/program.json").read_text())["source_core"]
    tables = [t["name"] for t in core["tables"]]
    roles = [
        [tables.index(atom["call"]["table"]) for atom in rule["body"]]
        for rule in core["rulesets"][0]["rules"]
    ]
    for seed in [193, 307]:
        rng = random.Random(seed)
        with (out / f"typed-{seed}.jsonl").open("w") as f:
            for w in worlds(corpus, "test"):
                frame = w["frames"][0]
                start = time.perf_counter()
                domains = defaultdict(list)
                all_refs = []
                for addr, port in frame["updates"]:
                    ref = dict(address=addr, version=port["version"])
                    domains[port["table"]].append(ref)
                    all_refs.append(ref)
                allowed = [
                    i for i, role in enumerate(roles) if all(domains[t] for t in role)
                ]
                requests = []
                for token in range(1, 33):
                    # Preserve the fixed paid budget in a completely empty typed domain.
                    r = rng.choice(allowed or range(len(roles)))
                    parents = [rng.choice(domains[t] or all_refs) for t in roles[r]]
                    requests.append(dict(rule=r, token=token, run=1, parents=parents))
                f.write(
                    json.dumps(
                        dict(
                            input_id=w["input_id"],
                            requests=requests,
                            generation_s=time.perf_counter() - start,
                        )
                    )
                    + "\n"
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("corpus", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    generate(args.corpus, args.out)

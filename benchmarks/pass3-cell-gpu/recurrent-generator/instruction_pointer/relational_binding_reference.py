"""Exact typed-random known-name mass and expected distinct recall; no candidate tuples enumerated."""

import gzip
import json
import math
import pickle
from collections import Counter, defaultdict

from partner_index_worlds import args
from relational_corpus import directory


def reference(a):
    root = directory(a)
    with gzip.open(root / "corpus.pkl.gz", "rb") as f:
        catalogs, splits = pickle.load(f)
    output = {}
    for split in ("binding_test", "validation"):
        stats = defaultdict(Counter)
        for _, cid, state, labels, source in splits[split]:
            _, layouts, roles = catalogs[cid]
            counts = Counter(p[3] for p in state["ports"])
            menu = {
                t: roles[layouts[t][0][0]]
                for t in state["menu"]
                if all(counts[k] for k in roles[layouts[t][0][0]])
            }
            probs = [
                1 / (len(menu) * math.prod(counts[k] for k in menu[t]))
                for t, _ in labels
            ]
            for tag in ("all", source):
                row = stats[tag]
                row["states"] += 1
                row["mass"] += sum(probs)
                row["recall32"] += sum(1 - (1 - p) ** 32 for p in probs) / len(probs)
                row["ce"] -= sum(math.log(p) for p in probs) / len(probs)
        output[split] = {
            tag: {k: v / r["states"] if k != "states" else v for k, v in r.items()}
            for tag, r in stats.items()
        }
    (root / "binding-random.json").write_text(json.dumps(output, indent=2))


if __name__ == "__main__":
    reference(args())

"""Describe evidenced state and Recipe diversity before interpreting generalization curves."""

import gzip
import json
import pickle
from collections import Counter, defaultdict

from int_parameters import StructuralBake, digest
from partner_index_worlds import args
from relational_corpus import directory


def inventory(a):
    root = directory(a)
    with gzip.open(root / "corpus.pkl.gz", "rb") as f:
        catalogs, parts = pickle.load(f)
    normalized = {}
    for cid, (prog, layouts, _) in catalogs.items():
        rules = StructuralBake(prog).rules
        signatures = [
            digest([(rules[r].key, wires) for r, _, wires in body]) for body in layouts
        ]
        normalized[cid] = signatures
    sets = {}
    result = {}
    for split, rows in parts.items():
        counts = Counter()
        groups = defaultdict(set)
        for key, cid, state, targets, family in rows:
            receipts = state.get("request_receipts", ())
            flags = state.get("rule_state", {})
            counts["with_rule_telemetry"] += bool(flags)
            counts["with_receipts"] += bool(receipts)
            counts["with_retirement_in_publication"] += state["response"][2] > 0
            counts["with_forwarded_port"] += any(p[5] for p in state["ports"])
            counts["with_named_producer"] += any(p[2] >= 0 for p in state["ports"])
            counts["with_versioned_port"] += any(p[0][2] > 0 for p in state["ports"])
            counts["with_multi_parent_target"] += any(
                len(refs) >= 3 for _, refs in targets
            )
            counts["with_multiple_named_targets"] += len(targets) > 1
            groups["program"].add(key[0])
            groups["catalog_integer_abstracted"].add(digest(normalized[cid]))
            for t, refs in targets:
                groups["target_template_integer_abstracted"].add(normalized[cid][t])
        sets[split] = groups
        result[split] = dict(
            states=len(rows),
            counts=counts,
            distinct={k: len(v) for k, v in groups.items()},
        )
    for split in ("validation", "binding_test"):
        result[split]["shared_with_train"] = {
            k: len(v & sets["train"][k]) for k, v in sets[split].items()
        }
    (root / "semantic-inventory.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    inventory(args())

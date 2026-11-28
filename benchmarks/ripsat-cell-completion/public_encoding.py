"""Encode public port fields identically for training and native generation."""

import hashlib
import json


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

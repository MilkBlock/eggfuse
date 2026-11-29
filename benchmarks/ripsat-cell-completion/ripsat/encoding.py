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


def public_frames(frames):
    rows, fields = {}, {}
    for f in frames:
        for a in f["retired"]:
            key = a["token"], a["op"]
            rows.pop(key, None)
            fields.pop(key, None)
        for a, v in f["updates"]:
            rows[a["token"], a["op"]] = [a, v]
        for a, v, vs in f["observed_fields"]:
            fields[a["token"], a["op"]] = [a, v, vs]
        yield {
            "run": f["run"],
            "updates": list(rows.values()),
            "observed_fields": list(fields.values()),
        }

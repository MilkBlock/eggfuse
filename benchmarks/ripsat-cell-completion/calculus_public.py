"""Reconstruct live named/versioned public rows after each native publication."""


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

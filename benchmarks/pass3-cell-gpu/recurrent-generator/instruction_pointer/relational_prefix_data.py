"""Merge verified fine-grained replay states into the locked corpus without copying receipt histories."""

import gzip
import hashlib
import json
import pickle
import sqlite3
from functools import lru_cache
from pathlib import Path

from int_parameters import digest
from relational_corpus import directory
from scaling_archive import load


def advance(history, receipt):
    history.update(json.dumps(receipt, separators=(",", ":")).encode() + b"\n")


def annotate(a):
    """Retain all observed productive targets when independent trajectories reach the same prefix."""
    import os

    root = Path(os.environ["ARTIFACT_ROOT"])
    home = directory(a)
    db = sqlite3.connect(home / "prefixes.sqlite")
    db.execute(
        "CREATE TABLE IF NOT EXISTS label(identity TEXT, token BLOB, PRIMARY KEY(identity,token))"
    )
    rows = db.execute(
        "SELECT path, sha, program, catalog, payload FROM tape ORDER BY path"
    )
    for path, sha, program, catalog, payload in rows:
        archive = root / path
        if hashlib.sha256(archive.read_bytes()).hexdigest() != sha:
            raise ValueError("prefix source changed")
        source = load(archive)
        origins = dict(source["origins"])
        frames, receipts = pickle.loads(gzip.decompress(payload))
        history = hashlib.sha256()
        cut = 0
        labels = []
        for state, event in zip(frames, source["events"], strict=True):
            fk = digest((program, catalog, state))
            for group in ("generated", "assisted"):
                for i in range(len(event[group])):
                    run, _, tid, refs, reply = record = receipts[cut]
                    if run != state["run"]:
                        raise ValueError("receipt belongs to a different frame")
                    if i and origins.get(reply[0], 0) > 0 and reply[1] == 0:
                        labels.append(
                            (
                                digest((fk, history.hexdigest())),
                                pickle.dumps((tid, refs), protocol=5),
                            )
                        )
                    advance(history, record)
                    cut += 1
        if cut != len(receipts):
            raise ValueError("unconsumed native history")
        with db:
            db.executemany("INSERT OR IGNORE INTO label VALUES(?,?)", labels)
    missing = db.execute(
        "SELECT count(*) FROM prefix p WHERE NOT EXISTS "
        "(SELECT 1 FROM label l WHERE l.identity=p.identity)"
    ).fetchone()[0]
    orphans = db.execute(
        "SELECT count(*) FROM label l LEFT JOIN prefix p USING(identity) "
        "WHERE p.identity IS NULL"
    ).fetchone()[0]
    if missing or orphans:
        raise ValueError(("labels do not reconcile", missing, orphans))
    stats = dict(
        states=db.execute("SELECT count(*) FROM prefix").fetchone()[0],
        named_targets=db.execute("SELECT count(*) FROM label").fetchone()[0],
        programs=db.execute("SELECT count(DISTINCT program) FROM tape").fetchone()[0],
        tapes=db.execute("SELECT count(*) FROM tape").fetchone()[0],
        known_atom_effect_ids=False,
    )
    (home / "prefix-inventory.json").write_text(json.dumps(stats, indent=2))
    db.close()
    print(stats, flush=True)


class ReplayRows:
    def __init__(self, existing, db, rows):
        self.existing = existing
        self.db = db
        self.rows = rows

    def __len__(self):
        return len(self.existing) + len(self.rows)

    @lru_cache(maxsize=32)
    def tape(self, path):
        (payload,) = self.db.execute(
            "SELECT payload FROM tape WHERE path=?", (path,)
        ).fetchone()
        return pickle.loads(gzip.decompress(payload))

    def __getitem__(self, i):
        if i < len(self.existing):
            return self.existing[i]
        identity, path, program, catalog, frame, cut, labels = self.rows[
            i - len(self.existing)
        ]
        frames, receipts = self.tape(path)
        s = dict(frames[frame], request_receipts=tuple(receipts[:cut]))
        return (program, catalog, identity), catalog, s, labels, "native-prefix"


def attach(a, data, count):
    home = directory(a)
    inventory = json.loads((home / "prefix-inventory.json").read_text())
    db = sqlite3.connect("file:" + str(home / "prefixes.sqlite") + "?mode=ro", uri=True)
    selected = set(data.ids)
    train = data.rows["train"]
    all_programs = {r[0][0] for r in train}
    allowed = {train[i][0][0] for i in selected}
    forbidden = {
        r[0][0] for split in ("validation", "binding_test") for r in data.rows[split]
    }
    allowed.difference_update(forbidden)
    # Same state identity for both stores, despite their different on-disk representations.
    known = set()
    for (program, catalog, _), _, s, _, _ in train:
        if program not in allowed or "request_receipts" not in s:
            continue
        public = {k: v for k, v in s.items() if k != "request_receipts"}
        h = hashlib.sha256()
        for receipt in s["request_receipts"]:
            advance(h, receipt)
        known.add(digest((digest((program, catalog, public)), h.hexdigest())))
    query = (
        "SELECT p.identity,p.path,t.program,t.catalog,p.frame,p.cut,l.token "
        "FROM prefix p JOIN tape t USING(path) JOIN label l USING(identity) ORDER BY p.identity"
    )
    rows = []
    overlaps = set()
    for identity, path, program, catalog, frame, cut, token in db.execute(query):
        if program not in all_programs or program in forbidden:
            raise ValueError("unlocked training program or held-program overlap")
        if program not in allowed:
            continue
        if identity in known:
            overlaps.add(identity)
            continue
        if rows and rows[-1][0] == identity:
            rows[-1][-1].append(pickle.loads(token))
        else:
            if len(rows) == count:
                break
            rows.append(
                (identity, path, program, catalog, frame, cut, [pickle.loads(token)])
            )
    if len(rows) != count:
        raise ValueError(
            f"only {len(rows)} unique additional states for request {count}"
        )
    n = len(train)
    data.rows["train"] = ReplayRows(train, db, rows)
    data.groups["regular"].extend(range(n, n + len(rows)))
    data.ids = sorted([*data.ids, *range(n, n + len(rows))])
    data.split = dict(
        data.split,
        prefix=dict(
            inventory=inventory,
            count=count,
            overlaps_before_limit=len(overlaps),
            states_sha=digest([r[0] for r in rows]),
            named_targets=sum(len(r[-1]) for r in rows),
        ),
    )


if __name__ == "__main__":
    from partner_index_worlds import args

    annotate(args())

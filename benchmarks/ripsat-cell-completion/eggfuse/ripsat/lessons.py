"""Native calculus demonstration, RL playground and full-lesson data production."""

import hashlib
import json
import random
from pathlib import Path
from tempfile import TemporaryDirectory

from .data import ASSETS
from .graphs import canonical, runtime_rows
from .native import capture_session, receiver


class NoProductiveCore(ValueError):
    """The donor has no proper one- or two-call productive calculus core."""


def _digest(rows):
    return hashlib.sha256(canonical(runtime_rows(rows), pin_boundaries=True)).hexdigest()


def _dependencies(rows):
    producers = {}
    for index, row in enumerate(rows):
        values = row["values"]
        if row["subsumed"] or not values or values[-1].get("sort") != "Math" or "eq" not in values[-1]:
            raise ValueError("Expected live Math constructor facts")
        result = values[-1]["eq"]
        if result in producers:
            raise ValueError("Initial e-class has multiple producers")
        producers[result] = index
    try:
        edges = [{producers[v["eq"]] for v in row["values"][:-1] if "eq" in v} for row in rows]
    except KeyError as exc:
        raise ValueError("Initial facts contain a missing producer") from exc
    pending = set(range(len(edges)))
    while pending:
        ready = {i for i in pending if edges[i].isdisjoint(pending)}
        if not ready:
            raise ValueError("Cyclic constructor input requires an explicit boundary contract")
        pending -= ready
    return edges


def _ancestors(i, edges):
    pending = [i]
    seen = set()
    while pending:
        node = pending.pop()
        if node not in seen:
            seen.add(node)
            pending.extend(edges[node])
    return seen


def demonstrations(stage):
    """Iterate productive native CE targets with their actual public and draft prefixes."""
    seen = {}
    credit = dict(stage["credit"])
    for q in stage["requests"]:
        run = q["run"]
        draft = seen.setdefault(run, [])
        if credit.get(q["token"], 0) > 0:
            yield dict(run=run, draft=list(draft), target=q,
                       frames=[f for f in stage["frames"] if f["run"] <= run])
        draft.append(q)


def build_full_lesson(initial, *, seed=0, program=None):
    """Create one seeded path from a proper productive core to the complete donor.

    Each non-core stage adds one typed constructor from the donor. Policy-facing
    playgrounds contain initial facts only (plus a bookkeeping uid). Stages keep
    offline reference receipts for scoring, verification and teacher forcing.
    """
    program = Path(program) if program is not None else ASSETS / "calculus.json"
    initial = list(initial)
    edges = _dependencies(initial)
    full = set(range(len(initial)))
    rng = random.Random(seed)
    cache = {}
    with TemporaryDirectory() as tmp, capture_session(None, program, Path(tmp) / "frames") as capture, receiver(None, program) as (execute, _):
        def stage(indices):
            ids = tuple(sorted(indices))
            if ids not in cache:
                rows = [initial[i] for i in ids]
                w = capture(rows)
                tape = w["requests"]
                cold = execute(rows, tape)
                oid = _digest(w["final"])
                if not w["changed"] or w["changed"][-1] or cold["unused"] or _digest(cold["final"]) != oid:
                    raise ValueError("Native saturation and independent request replay disagree")
                credit = cold["credit"]["origins"]
                parent_credit = dict(credit)
                cache[ids] = dict(uid=_digest(rows), oid=oid, initial=rows, source_ids=list(ids),
                                  requests=tape, frames=w["frames"], terminal_rows=len(runtime_rows(w["final"])),
                                  runs=len(w["frames"]), reference_calls=len(tape), credit=credit,
                                  effective_ops=sum(parent_credit.get(q["token"], 0) for q in tape if q["parents"]))
            return cache[ids]

        eligible = []
        for i, row in enumerate(initial):
            if row["table"] in ("Diff", "Integral"):
                core = _ancestors(i, edges)
                if core != full:
                    candidate = stage(core)
                    if 1 <= candidate["reference_calls"] <= 2 and candidate["effective_ops"] > 0:
                        eligible.append(core)
        if not eligible:
            raise NoProductiveCore("No proper productive calculus core in this donor")
        active = rng.choice(eligible).copy()
        stages = [stage(active)]
        while active != full:
            available = sorted(i for i in full-active if edges[i] <= active)
            connected = [i for i in available if edges[i] & active]
            active.add(rng.choice(connected or available))
            stages.append(stage(active))
    return dict(schema="eggfuse.full-lesson/v1", program_sha256=hashlib.sha256(program.read_bytes()).hexdigest(),
                donor_uid=stages[-1]["uid"], seed=seed, stages=stages, dl=list(demonstrations(stages[0])),
                playgrounds=[dict(uid=s["uid"], initial=s["initial"]) for s in stages[1:]])


def repair_demonstrations(initial, sampled_page, *, prior=(), program=None):
    """Mine productive single-slot replacements on an independently audited offline fork.

    Input pages contain only signed requests in issue order. Later requests
    remain fixed during whole-page comparison; the CE context ends at the slot.
    """
    if not sampled_page:
        return []
    program = Path(program) if program is not None else ASSETS / "calculus.json"
    page, prefix = list(sampled_page), list(prior)
    run = page[0]["run"]
    if run < 1 or any(q["run"] != run for q in page) or any(q["run"] >= run for q in prefix):
        raise ValueError("Expected earlier published Runs and one signed page")
    ids = [q["token"] for q in prefix + page]
    if len(ids) != len(set(ids)):
        raise ValueError("Request token identities must be unique")
    with receiver(None, program) as (execute, frames):
        fork = execute(initial, prefix, through=run-1, audit_next=True)
        if fork["unused"]:
            raise ValueError("Unconsumed request in the supplied prefix")
        # Capture the exact autonomous observation independently of the offline audit.
        execute(initial, prefix, through=run-1)
        public = [json.loads(line) for line in frames.read_text().splitlines()]
        if not public or public[-1]["run"] != run:
            raise ValueError("The requested publication is closed")

        def gains(requests):
            receipt = execute(initial, prefix + requests, through=run)
            if receipt["unused"]:
                raise ValueError("Unconsumed signed request during repair replay")
            credit = dict(receipt["credit"]["origins"])
            return [credit.get(q["token"], 0) if q["parents"] else 0 for q in requests]

        base = sum(gains(page))
        results = []
        used = {(q["rule"], json.dumps(q["parents"], sort_keys=True)) for q in page}
        for q in fork["offline_next"]:
            if not q["parents"] or (q["rule"], json.dumps(q["parents"], sort_keys=True)) in used:
                continue
            for i, old in enumerate(page):
                target = dict(q, token=old["token"])
                draft = page[:i]
                scores = gains(draft + [target] + page[i+1:])
                gain = sum(scores) - base
                if gain > 0 and scores[i] > 0 and gains(draft + [target])[-1] > 0:
                    results.append(dict(run=run, draft=draft, frames=public, original=old,
                                        target=target, gain=gain, effective_ops=scores[i], slot=i))
        return sorted(results, key=lambda e: (-e["gain"], e["slot"]))


def draft_restarts(stage, draws, *, page_width=8, program=None):
    """Verify first-page RL restarts from a model's ordered complete Cell draws.

    Each draw supplies rule, parents and the measured number of generated symbols.
    Pass complete draws before END/SUBMIT. Repeated calls count toward neural
    budgets and disappear from the signed draft. Results separate policy input
    from the offline recovery witness. Returns only still-incomplete prefixes.
    """
    draws = list(draws)
    if page_width < 1 or len(draws) > page_width:
        raise ValueError("First-page draws exceed the configured capacity")
    program = Path(program) if program is not None else ASSETS / "calculus.json"
    initial = stage["initial"]
    first = [q for q in stage["requests"] if q["run"] == 1]
    results = []
    draft = []
    consumed_symbols = 0
    seen = set()
    with receiver(None, program) as (execute, frames):
        for n in range(len(draws)+1):
            if n:
                q = draws[n-1]
                if type(q["symbols"]) is not int or q["symbols"] <= 0:
                    raise ValueError("A complete draw must report a positive symbol count")
                consumed_symbols += q["symbols"]
                key = (q["rule"], json.dumps(q["parents"], sort_keys=True))
                if key in seen:
                    continue
                seen.add(key)
                draft.append(dict(rule=q["rule"], parents=q["parents"], run=1, token=len(draft)+1))
            missing = [q for q in first if (q["rule"], json.dumps(q["parents"], sort_keys=True)) not in seen]
            if not missing or n+len(missing) > page_width:
                continue
            rest = [dict(q, token=len(draft)+j+1) for j, q in enumerate(missing)]
            tape = draft + rest
            run = 1
            # The original schedule determines when the native continuation closes.
            while True:
                state = execute(initial, tape, through=run)
                if state["unused"]:
                    raise ValueError("Unconsumed native restart witness")
                last = json.loads(frames.read_text().splitlines()[-1])
                if last["run"] <= run:
                    break
                next_page = execute(initial, tape, through=run, audit_next=True)["offline_next"]
                if not next_page:
                    break
                tape.extend(next_page)
                run += 1
            cold = execute(initial, tape)
            if not cold["unused"] and _digest(cold["final"]) == stage["oid"]:
                public = dict(uid=stage["uid"], initial=initial, draft=list(draft), page_width=page_width,
                              consumed_draws=n, consumed_symbols=consumed_symbols)
                results.append(dict(playground=public, offline=dict(remaining=len(missing),
                                    completion=tape[len(draft):], terminal_uid=stage["oid"])))
    return results

"""Fresh native training worlds with asymmetric multi-table graph and price queries."""

import random

VERSION = 1
# Structural groups belong to one split for the life of this corpus.
TRAIN = ("walk", "reverse", "fan", "closure", "price")
RESERVED = ("diamond-intersection", "two-price-bounds")


def source(index):
    rng = random.Random(338376223984 + index)
    family = TRAIN[index % len(TRAIN)]
    n = rng.randint(24, 62)
    degree = rng.choice([3, 4, 5])
    # Program-wide unique values make resume and disjoint instances explicit.
    # The visible graph itself is resampled independently of addresses.
    vertex = [index * 100000 + x for x in rng.sample(range(1000, 99000), n)]
    edges = []
    for row in vertex:
        for v in rng.sample(vertex, degree):
            edges.append((row, v))
    rng.shuffle(edges)
    facts = []
    for a, b in edges:
        facts.append(f"(BCWay {a} {b})")
        if rng.random() < 0.8:
            facts.append(f"(BCTrip {b} {a})")
    for v in vertex:
        if rng.random() < 0.75:
            facts.append(f"(BCAdmit {v})")
    rng.shuffle(facts)
    setup = [
        "(relation BCWay (i64 i64))",
        "(relation BCTrip (i64 i64))",
        "(relation BCAdmit (i64))",
        "(relation BCMid (i64 i64 i64))",
        "(relation BCRoute (i64 i64 i64 i64))",
        "(relation BCScore (i64 i64 i64 i64))",
        "(ruleset bcsetup)",
        "(ruleset bcextend)",
        "(ruleset bcfinish)",
    ]
    a, b = ("(BCWay x y)", "(BCTrip y z)")
    if family == "reverse":
        a, b = "(BCWay y x)", "(BCTrip z y)"
    elif family == "fan":
        a, b = "(BCWay y x)", "(BCWay y z)"
    elif family == "closure":
        a, b = "(BCWay x y)", "(BCTrip y z) (BCTrip z x)"
    elif family == "price":
        setup += [
            "(function BCRate (i64) i64 :merge (min old new))",
            "(relation BCQuote (i64 i64))",
            "(ruleset bcreprice)",
            "(rule ((BCQuote n v)) ((set (BCRate n) v)) :ruleset bcreprice)",
        ]
        for v in vertex:
            facts.extend(
                (f"(set (BCRate {v}) 101)", f"(BCQuote {v} {rng.randrange(100)})")
            )
        b += " (= (BCRate y) price) (< price 70)"
    guard = "(!= x z)" if family != "fan" else "(< x z)"
    setup += [
        f"(rule ({a} {b} {guard}) ((BCMid x y z)) :ruleset bcsetup)",
        "(rule ((BCMid x y z) (BCWay z w) (BCAdmit w) (!= x w)) "
        "((BCRoute x y z w)) :ruleset bcextend)",
        "(rule ((BCRoute x y z w) (BCAdmit x)) "
        "((BCScore x y z (- w x))) :ruleset bcfinish)",
    ]
    phases = "(run bcreprice) " if family == "price" else ""
    schedule = (
        "(run-schedule " + phases + "(run bcsetup) (run bcextend) (run bcfinish))"
    )
    return family, "\n".join([*setup, *facts, schedule, ""])


def varied_source(index):
    """Keep every field binding explicit while varying the rest of the program structure."""
    family, base = source(index)
    rng = random.Random(9916031 + index)
    lines = base.splitlines()
    rules = [line for line in lines if line.startswith("(rule ")]
    init = [line for line in lines if not line.startswith(("(rule ", "(run-schedule "))]
    modified = []
    for line in rules:
        if ":ruleset bcextend" in line:
            relation = rng.choice(("BCWay", "BCTrip"))
            continuation = rng.choice(("z w", "w z", "y w", "w y", "x w"))
            check = rng.choice(("w", "x", "z", "y"))
            line = line.replace("(BCWay z w)", f"({relation} {continuation})")
            line = line.replace("(BCAdmit w)", f"(BCAdmit {check})")
        elif ":ruleset bcfinish" in line:
            check = rng.choice("xyzw")
            args = rng.sample("xyzw", 2)
            op = rng.choice(("+", "-", "min", "max"))
            line = line.replace("(BCAdmit x)", f"(BCAdmit {check})")
            # All four witness values are recoverable if needed from the BCRoute parent.
            line = line.replace("(- w x)", f"({op} {args[0]} {args[1]})")
        modified.append(line)
    depth = rng.randint(0, 3)
    extra = []
    previous = "BCScore"
    for depth_i in range(depth):
        name = f"BCReport{depth_i}"
        stage = f"bcreport{depth_i}"
        pivot = rng.choice("xyzw")
        relation = rng.choice(("BCWay", "BCTrip"))
        cols = rng.sample(list("xyzw"), 3)
        init += [f"(relation {name} (i64 i64 i64 i64))", f"(ruleset {stage})"]
        modified.append(
            f"(rule (({previous} x y z w) ({relation} {pivot} q) "
            f"(< q {pivot})) (({name} {' '.join(cols)} q)) :ruleset {stage})"
        )
        extra.append(f"(run {stage})")
        previous = name
    schedule = lines[-1][:-1] + " " + " ".join(extra) + ")"
    return family, "\n".join([*init, *modified, schedule, ""])

"""Verify observed fork groups separately from per-row mode counts."""

STAGES = ("candidates", "selected", "productive", "issued")


def _count(n):
    return type(n) is int and n >= 0


def check_retention(issue):
    if "retention" not in issue:
        return
    report = issue["retention"]
    losses = report["losses"]
    forks = losses["branching"]
    available = {**issue["counts"], "issued": issue["issued"]}
    if report["version"] != "ds_slot_retention_v1" or set(forks) != set(STAGES):
        raise ValueError("unsupported fork evidence")
    previous = None
    for name in STAGES:
        stage = report["stages"][name]
        for family in ("later", "third"):
            block = stage[family]
            if (
                not all(_count(block[k]) for k in ("prefixes", "branching", "independent"))
                or not block["independent"] <= block["branching"] <= block["prefixes"]
                or any(
                    block[k] > stage["later"][k] for k in ("prefixes", "branching", "independent")
                )
                or previous
                and any(block[k] > report["stages"][previous][family][k] for k in block)
            ):
                raise ValueError("inconsistent prefix inventory")
        if not _count(forks[name]) or forks[name] > min(
            stage["later"]["branching"], available[name] // 2
        ):
            raise ValueError("invalid last-slot branching")
        if previous:
            gap = losses[previous + "_to_" + name]
            reasons = gap["by_reason"]
            mixed = gap["multiple"]
            if (
                not _count(gap["lost"])
                or not all(isinstance(k, str) and k and _count(v) and v for k, v in reasons.items())
                or not gap["lost"] == forks[previous] - forks[name] == sum(reasons.values())
                or any(
                    not _count(m["groups"]) or not m["groups"] or len(set(m["reasons"])) < 2
                    for m in mixed
                )
                or sum(m["groups"] for m in mixed) != reasons.get("multiple", 0)
            ):
                raise ValueError("unreconciled fork loss")
        previous = name

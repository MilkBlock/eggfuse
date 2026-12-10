"""Record three autonomous evaluation panels and the measured costs for every round."""
import argparse
import json
from pathlib import Path

from mlflow import MlflowClient

parser = argparse.ArgumentParser()
parser.add_argument("folder", type=Path)
parser.add_argument("--experiment", default="1")
parser.add_argument("--name", default="4M terminal FCD CE + Native RLOO, 16 rounds")
parser.add_argument("--db", type=Path, default=Path.home() / "Library/Application Support/CEMResearch/round-tracking/rounds.db")
args = parser.parse_args()
client = MlflowClient(tracking_uri="sqlite:///" + str(args.db))
run = client.create_run(args.experiment, tags={"mlflow.runName": args.name}).info.run_id
try:
    previous = None
    for path in sorted(args.folder.glob("round-*.json")):
        data = json.loads(path.read_text())
        step = data["round"]
        if previous is not None and previous != data["before"]["worlds"]:
            raise ValueError(f"evaluation discontinuity at round {step}")
        previous = data["after_rl"]["worlds"]
        if step == 1:
            if "workers" in data:
                client.log_param(run, "workers", data["workers"])
            for name in ("params", "seed", "ce_actions", "rl_worlds"):
                client.log_param(run, name, data[name])
        values = {name: data[name] for name in ("seconds", "training_effective", "rl_updates", "logp_error")}
        values.update({"seconds_" + name: value for name, value in data["clock"].items()})
        for stage in ("before", "after_ce", "after_rl"):
            worlds = data[stage]["worlds"]
            if len(worlds) != 128:
                raise ValueError(f"incomplete {stage} panel at round {step}")
            for key in ("effective", "paid", "ticks", "coverage90", "regions", "all_goals"):
                values[f"{stage}_{key}"] = sum(w[key] for w in worlds)
            values[f"{stage}_distinct_fingerprints"] = len({w["fingerprint"] for w in worlds} - {None})
        for name, value in values.items():
            client.log_metric(run, name, value, step=step)
        client.log_artifact(run, str(path))
except Exception:
    client.set_terminated(run, "FAILED")
    raise
client.set_terminated(run)
print(run)

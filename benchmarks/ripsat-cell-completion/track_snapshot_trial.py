"""Archive the matched student results and their lineage in the research MLflow DB."""
import hashlib
import json
import sys
from pathlib import Path
from mlflow import MlflowClient

root=Path(sys.argv[1])
db=Path.home()/"Library/Application Support/CEMResearch/round-tracking/rounds.db"
client=MlflowClient(tracking_uri="sqlite:///"+str(db))
for seed in (71,113):
    path=root/f"student-{seed}.json"
    result=json.loads(path.read_text())
    stages=("strict","snapshot","strict_ce","snapshot_ce")
    assert all(len(result[k]["worlds"])==128 for k in stages)
    run=client.create_run("1",tags={"mlflow.runName":f"Current snapshot FCD w512 seed {seed}"}).info.run_id
    for name, val in dict(seed=seed, ce_actions=result["training"]["actions"], ce_steps=16,
                          ce_states=128,lr=1e-5,starting_round=16,
                          weights_sha256=hashlib.sha256(path.with_suffix(".pt").read_bytes()).hexdigest(),
                          parent_sha256=hashlib.sha256((Path("/Volumes/CEMScalingDec10")/f"d512-s{seed}-F25/round-16/model.pt").read_bytes()).hexdigest()).items():
        client.log_param(run,name,val)
    for stage in stages:
        worlds=result[stage]["worlds"]
        for key in ("effective","paid","ticks","coverage90","regions","all_goals"):
            client.log_metric(run,stage+"_"+key,sum(w[key] for w in worlds))
        client.log_metric(run,stage+"_nonempty_fp",len({w["fingerprint"] for w in worlds}-{None}))
        client.log_metric(run,stage+"_panel_seconds",result[stage]["seconds"])
    client.log_artifact(run,str(path))
    client.set_terminated(run)
    print(seed,run)

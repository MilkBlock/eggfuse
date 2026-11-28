"""Fixed-policy CCP v0.1 execution of a saved relational checkpoint."""
from functools import lru_cache
from types import SimpleNamespace

import torch

from exposure_data import observed
from exposure_policy import policy
from relational_cell import RelationalCell
from scaling_archive import directory


@lru_cache(8)
def environment(options,case):
    a=SimpleNamespace(**dict(options))
    a._native_scratch = None
    directory(a)
    _, world, align=policy(a,case,"random",False)
    return a,world,align


@torch.no_grad()
def measure(options,checkpoint,cases=("loopfact",),caps=(256,)):
    torch.set_num_threads(1)
    snap=torch.load(checkpoint,map_location="cpu",weights_only=True)
    net=RelationalCell(snap["width"],snap["depth"])
    net.load_state_dict(snap["model"])
    net.eval()
    results=[]
    for case in cases:
        a,w,align=environment(options,case)
        for seed in (193,307):
            for cap in caps:
                r,trace=observed(w,align,a,net,seed,cap)
                ops={e["uid"]:e["effective_ops"] for e in trace.entries.values()}
                for h in trace.higher.values():
                    ops.update((step["uid"],step["effective_ops"]) for step in h["steps"])
                ordered=[ops[rep[0]] for *_,rep in trace.responses]
                assert len(ordered)==r["stats"]["paid"] and sum(ordered)==r["ops"]
                first=next((j for j,v in enumerate(ordered,1) if v),len(ordered))
                results.append(dict(case=case,seed=seed,cap=cap,paid=len(ordered),
                                    continuation_ept=sum(ordered[first:])/(len(ordered)-first) if first<len(ordered) else None,
                                    higher_selected=r["stats"].get("higher_selected",0),
                                    higher_completed=r["stats"].get("higher_completed",0),
                                    **{k:r[k] for k in ("ops","covered","reference","coverage","ept","eps","graph","facts","receipts","wall")}))
    return results

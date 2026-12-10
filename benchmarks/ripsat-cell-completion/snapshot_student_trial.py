"""Compare frozen and short-CE students from identical initial four-region worlds."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import random
from time import perf_counter

from cem_v11.structured_transfer import load_structured_student
from end_completion_eval import bench
from exploration_rloo import (LIBRARY, LiveBake, NativePrefix, WorldRequest, base_catalog,
                              episode, open_world, rollout, torch)
from exploration_nodes import fingerprint, semantic_nodes
from end_completion_eval import scope, with_reference_closures


def evaluate(net, library, n, *, programs=None, first_seed=7600):
    worlds = []
    start = perf_counter()
    for i in (range(len(bench.PROGRAMS)) if programs is None else programs):
        path = bench.fixture(i)
        jobs = [WorldRequest(path, bench.memory(i,s,4), 282691+s, catalogue=bench.base_catalog(path),
                             bake=True, trace_public=True) for s in range(first_seed, first_seed+n)]
        with torch.no_grad():
            rows = rollout(net.eval(), jobs, version="snapshot-trial", native_library=library,
                           event_mode="unified_query")
        closures=with_reference_closures(path,jobs,rows)
        for job, row, closure in closures:
            goals = bench.terminal_goals(i,bench.grounded_terms(job.initial))
            covered = goals & bench.grounded_terms(row["receipt"]["final"])
            stats = row["reward"]
            namespace=scope(path,job.initial)
            initial=semantic_nodes(job.initial)
            extra=semantic_nodes(row["receipt"]["final"])-initial
            reference=semantic_nodes(closure["final"])-initial
            fp=fingerprint(namespace,extra,8)
            worlds.append(dict(fingerprint=fp if fp!=fingerprint(namespace,(),8) else None,
                               coverage90=int(bool(reference) and 10*len(reference & extra)>=9*len(reference)),program=i,seed=job.seed,regions=len(covered),all_goals=int(covered==goals),
                               effective=stats["effective"],paid=stats["paid"],ticks=stats["ticks"],
                               end=int(row["choices"][-1][0]=="end")))
    return dict(worlds=worlds,seconds=perf_counter()-start)


def train(net, root, examples, library, seed, updates):
    random.Random(seed).shuffle(examples)
    opt=torch.optim.AdamW(net.parameters(), lr=1e-5, weight_decay=0)
    net.train()
    seen = 0
    ledger = []
    for step in range(updates):
        opt.zero_grad(set_to_none=True)
        losses=[]
        targets=[]
        for ex in examples[step*8:step*8+8]:
            st=json.loads(gzip.decompress((root / ex["state"]).read_bytes()))
            q=ex["snapshot"][0]
            p=NativePrefix(**st["prefix"])
            data=p.open()
            path=Path(ex["program"])
            commands=[("recipe",q["rule"])] + [("port",(x["address"]["token"],x["address"]["op"],x["version"])) for x in q["parents"]]
            def fresh():
                return open_world(path,binary=library)
            # Replay the exact archived prefix with its original semantics. The
            # loss ends at issuance, before the new verifier supplies feedback.
            with fresh() as env:
                result=episode(net,env,dict(x=data["initial"]),base_catalog(path),1,0,
                               choices=commands+[("end",0)],prefix=p,
                               bake=LiveBake(lambda:json.loads(path.read_bytes()),fresh),
                               event_mode="unified_query")
            offset=result["suffix_offset"]
            assert result["choices"][offset:offset+len(commands)]==commands
            losses.append(-result["lp"][offset:offset+len(commands)].sum())
            targets.append(ex["state"])
            seen+=len(commands)
        loss=sum(losses)/sum(1+len(ex["snapshot"][0]["parents"]) for ex in examples[step*8:step*8+8])
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(),1.,error_if_nonfinite=True)
        opt.step()
        ledger.append(dict(loss=loss.item(),states=targets))
    return dict(actions=seen,updates=ledger)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("checkpoint","library","root","examples","out"):
        p.add_argument(name,type=Path)
    p.add_argument("seed",type=int)
    p.add_argument("--evaluate-saved",action="store_true")
    args=p.parse_args()
    torch.manual_seed(args.seed)
    torch.set_num_threads(1)
    model=load_structured_student(torch.load(args.checkpoint,weights_only=False)["model"])
    report=json.loads(args.out.read_text()) if args.evaluate_saved else {}
    for label,lib in (("strict",LIBRARY),("snapshot",args.library)):
        report[label]=evaluate(model,lib,32)
        args.out.write_text(json.dumps(report))
    if args.evaluate_saved:
        model.load_state_dict(torch.load(args.out.with_suffix(".pt"),weights_only=True))
        for label,lib in (("strict_ce",LIBRARY),("snapshot_ce",args.library)):
            report[label]=evaluate(model,lib,32)
        args.out.write_text(json.dumps(report))
        raise SystemExit(0)
    examples=list(map(json.loads,gzip.open(args.examples)))
    report["training"]=train(model,args.root,examples,LIBRARY,args.seed,16)
    report["snapshot_ce"]=evaluate(model,args.library,32)
    torch.save(model.state_dict(),args.out.with_suffix(".pt"))
    args.out.write_text(json.dumps(report))

"""Publish only sealed shard counts from a versioned corpus to the local SwanLab dashboard."""
import argparse
import fcntl
import json
import os
import shutil
import time
from pathlib import Path

import swanlab


def guard(logdir):
    volume = Path("/Volumes/Extreme SSD")
    mount = Path("/Volumes", logdir.resolve().parts[2])
    if not volume.is_mount() or not mount.is_mount():
        raise OSError("local SwanLab and physical corpus volumes must both be mounted")
    if shutil.disk_usage(mount).free < 2**30 or shutil.disk_usage(volume).free < 24*2**30:
        raise OSError("tracking reserve reached: one GiB on the database mount and 24 GiB on the physical disk")


def report(a):
    guard(a.logdir)
    with (a.corpus / "observer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        lineage = json.loads((a.corpus / "lineage.json").read_text())
        run = swanlab.init(name="Native 1B corpus · versioned singleton continuation",
                           project="eggfuse-harmonic", mode="local", log_dir=str(a.logdir),
                           tags=["data-production"], config={"source": str(a.corpus), **lineage})
        print("Purpose: Monitor accepted corpus world archives while the detached native collector runs.\n"
              "Changes: Rebuilt compiler with five-family native replay acceptance.\n"
              "Parameters: Singleton Submit, 64 worlds/shard, 24 GiB physical reserve, "
              "frozen policy, locked training split and a global goal of 1,000,000,000 positives.",
              flush=True)
        (a.corpus / "observer.pid").write_text(str(os.getpid()) + "\n")
        last = -1
        try:
            while True:
                guard(a.logdir)
                p = json.loads((a.corpus / "progress.json").read_text())
                step = p["new_version_standalone"]
                if step != last:
                    values = {f"corpus/{key}": p[key] for key in
                              ("parent_standalone", "new_version_standalone", "combined_verified",
                               "new_version_issued", "new_version_signed_ops", "new_version_shards",
                               "new_version_programs", "new_version_catalogs", "next_world",
                               "committed_collection_seconds")}
                    for family, count in p["standalone_by_family"].items():
                        values[f"family/{family}"] = count
                    values["storage/physical_free_gib"] = shutil.disk_usage(a.corpus).free / 2**30
                    run.log(values, step=step)
                    last = step
                with (a.corpus / "writer.lock").open("rb") as writer:
                    try:
                        fcntl.flock(writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        time.sleep(a.interval)
                        continue
                break
        finally:
            run.finish()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus", type=Path, required=True)
    p.add_argument("--logdir", type=Path, required=True)
    p.add_argument("--interval", type=int, default=10)
    report(p.parse_args())

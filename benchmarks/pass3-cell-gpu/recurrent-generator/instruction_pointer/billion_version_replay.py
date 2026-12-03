"""Gate a new collector signature on real, immutable worlds from the parent archive."""
import json
import pickle
import tempfile
import zipfile
from compression import zstd
from pathlib import Path

import torch
import billion_cell_corpus as corpus
from relational_cell import RelationalCell


def collection_config(a, fixed):
    return dict(version=corpus.VERSION, page=1, compiler=corpus.sha(a.compiler.read_bytes()),
                runtime=corpus.sha(a.runtime.read_bytes()), model=corpus.sha(a.weights.read_bytes()),
                source=corpus.sha(Path(corpus.__file__).with_name("billion_cell_worlds.py").read_bytes()),
                split=corpus.digest(fixed))


def load_policy(a):
    torch.set_num_threads(1)
    snap = torch.load(a.weights, map_location="cpu", weights_only=True)
    a.model = RelationalCell(snap["width"], snap["depth"])
    a.model.load_state_dict(snap["model"])
    a.model.eval()


def controls(a, archive, fixed):
    # Cover every issuing behavior across the five families in the last committed archive.
    selected = dict(fan="neural", closure="factorized-random", price="teacher-prefix-neural",
                    walk="teacher", reverse="teacher")
    results = []
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read("manifest.json"))
        config = collection_config(a, fixed)
        for name in ("source", "model", "split", "version", "page"):
            if config[name] != manifest["config"][name]:
                raise ValueError(f"parent {name} mismatch")
        for m in manifest["worlds"]:
            if selected.get(m["family"]) != m["policy"]:
                continue
            del selected[m["family"]]
            blob = z.read(f'{m["index"]}.zst')
            if corpus.sha(blob) != m["sha"]:
                raise ValueError("historical blob digest mismatch")
            old = pickle.loads(zstd.decompress(blob))
            with tempfile.TemporaryDirectory(dir=a.scratch) as t:
                ir = Path(t) / "program.json"
                ir.write_bytes(old["program"])
                corpus.replay_receipts(old, a.runtime, ir)
            new_blob, metadata = corpus.collect(a, m["index"], fixed)
            new = pickle.loads(zstd.decompress(new_blob))
            for key in ("index", "source", "program", "catalog", "program_sha", "address_seed",
                        "origins", "excluded", "frames", "teacher_graph", "policy", "family"):
                if old[key] != new[key]:
                    raise ValueError(f'regenerated {key} differs in historical world {m["index"]}')
            for key, value in metadata.items():
                if m[key] != json.loads(json.dumps(value)):
                    raise ValueError(f'historical {key} count differs in world {m["index"]}')
            results.append(dict(index=m["index"], family=m["family"], behavior=m["policy"],
                                issued=m["issued"], standalone=m["standalone"], signed_ops=m["signed_ops"],
                                program_sha=m["program"], old_blob_sha=m["sha"], terminal=m["terminal"],
                                native_frames=len(new["frames"]), by_status=m["by_status"]))
    if selected:
        raise ValueError(f"unrepresented historical controls: {selected}")
    return dict(status="pass", parent=manifest["config"], candidate=config, controls=results)

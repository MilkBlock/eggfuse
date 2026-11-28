"""Direct access to complete positive targets in immutable, locally generated shards."""

import bisect
import hashlib
import json
import pickle
import zipfile
from collections import defaultdict
from compression import zstd
from pathlib import Path

from billion_cell_corpus import examples


class ShardDataset:
    def __init__(self, root, *, policies=None):
        self.worlds = []
        self.ends = []
        count = 0
        for path in sorted(Path(root).glob("shard-*.zip")):
            with zipfile.ZipFile(path) as z:
                meta = json.loads(z.read("manifest.json"))
                for world in meta["worlds"]:
                    if policies and world.get("policy", "teacher") not in policies:
                        continue
                    n = world.get("standalone")
                    if n is None:
                        # The original multi-request pilot did not log strict per-program counts.
                        blob = z.read(f"{world['index']}.zst")
                        if hashlib.sha256(blob).hexdigest() != world["sha"]:
                            raise ValueError("legacy corpus record checksum failed")
                        data = pickle.loads(zstd.decompress(blob))
                        n = sum(
                            1
                            for _, pages in data["frames"]
                            for page in pages
                            if page
                            and not page[0][2][1]
                            and page[0][0] not in data["excluded"]
                            and data["origins"].get(page[0][2][0], 0) > 0
                        )
                    if n:
                        count += n
                        self.ends.append(count)
                        self.worlds.append((path, world))
        self.count = count

    def batch(self, indices):
        grouped = defaultdict(dict)
        for position, i in enumerate(indices):
            if not 0 <= i < self.count:
                raise IndexError(i)
            w = bisect.bisect_right(self.ends, i)
            ordinal = i - (self.ends[w - 1] if w else 0)
            grouped[w].setdefault(ordinal, []).append(position)
        result = [None] * len(indices)
        for w, ordinals in grouped.items():
            path, world = self.worlds[w]
            with zipfile.ZipFile(path) as z:
                blob = z.read(f"{world['index']}.zst")
            if hashlib.sha256(blob).hexdigest() != world["sha"]:
                raise ValueError("local training record checksum failed")
            data = pickle.loads(zstd.decompress(blob))
            rows = examples(data, ordinals)
            for ordinal, item in zip(sorted(ordinals), rows, strict=True):
                for pos in ordinals[ordinal]:
                    result[pos] = item
        return result

    def sample(self, rng, size):
        return self.batch(rng.sample(range(self.count), size))

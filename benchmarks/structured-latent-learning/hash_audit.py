"""Count distinct canonical public records colliding under the Foundation E input."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path


@lru_cache(65536)
def bucket(chunk):
    h = hashlib.blake2b(chunk, digest_size=2).digest()
    return h[0] % 128, 1 if h[1] & 1 else -1


def direction(record):
    raw = record.encode()
    counts = [0] * 128
    for i in range(0, len(raw), 4):
        j, sign = bucket(raw[i:i+4])
        counts[j] += sign
    scale = math.gcd(*counts) or 1
    return tuple(x // scale for x in counts)


def audit(manifest):
    m = json.loads(manifest.read_bytes())
    seen = {}
    by_direction = defaultdict(list)
    domains = Counter()
    near = Counter()
    freq = Counter()
    examples = []
    for path in [s[0] for s in m['shards']] + [m['pages']]:
        with gzip.open(path, 'rt') as f:
            for row in map(json.loads, f):
                if 'plan' not in row:
                    continue
                p = row['plan']
                for rec in p['records']:
                    if rec not in seen:
                        d = direction(rec)
                        seen[rec] = d
                        by_direction[d].append(rec)
                for domain in p['domains']:
                    records = {p['records'][j-3] for j in domain if j >= 3}
                    if not records:
                        continue
                    kind = 'port' if next(iter(records)).startswith('["port"') else 'recipe'
                    freq[kind] += 1
                    if len(set(seen[r] for r in records)) < len(records):
                        domains[kind] += 1
                    # Deterministic subset for high cosine pairs; exact collisions use every domain.
                    if freq[kind] <= 128:
                        vectors = [(r, seen[r], math.sqrt(sum(x*x for x in seen[r]))) for r in sorted(records)]
                        for i,(a,x,n) in enumerate(vectors):
                            for b,y,o in vectors[i+1:]:
                                if n*o and sum(u*v for u,v in zip(x,y))/(n*o) >= .99:
                                    near[kind] += 1
                                    if len(examples)<8:
                                        examples.append([kind,a,b])
    groups = [rs for rs in by_direction.values() if len(rs)>1]
    return dict(records=len(seen), distinct_directions=len(by_direction), collision_groups=len(groups),
                collision_members=sum(map(len,groups)), domains=dict(freq), colliding_domains=dict(domains),
                near_pair_occurrences_first_128_domains=dict(near), near_examples=examples,
                collisions_examples=[rs[:2] for rs in groups[:4]])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('manifest', type=Path)
    parser.add_argument('result', type=Path)
    args = parser.parse_args()
    args.result.write_text(json.dumps(audit(args.manifest),indent=2))

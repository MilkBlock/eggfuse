"""Pure representation diagnostics; synthetic transformations are never admitted as Native traces."""
from collections import Counter,defaultdict
import gzip
import json
import math
from pathlib import Path
import statistics
import sys
from hash_audit import direction


def cosine(v,w):
    a=math.sqrt(sum(x*x for x in v));b=math.sqrt(sum(x*x for x in w))
    return sum(x*y for x,y in zip(v,w))/(a*b) if a*b else 0.


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'))


def audit(root):
    m=json.loads((root/'manifest.json').read_bytes())
    seen=set()
    real={}
    order=[];field=[]
    for path,_ in m['shards']:
        for row in map(json.loads,gzip.open(path,'rt')):
            if 'plan' not in row:continue
            p=row['plan']
            for rec in p['records']:
                if rec in seen:continue
                seen.add(rec);obj=json.loads(rec)
                if obj[0]=='port':
                    # Retain identity and version, interchange two unequal publicly observed payload fields.
                    obs=obj[-1]
                    if isinstance(obs,list) and len(obs)>1 and isinstance(obs[1],list) and len(obs[1])>=2 and obs[1][0]!=obs[1][1]:
                        obs[1][0],obs[1][1]=obs[1][1],obs[1][0]
                        field.append(cosine(direction(rec),direction(canonical(obj))))
                elif isinstance(obj[0],list):
                    ops=obj[0]
                    # First adjacent pair of different instructions with the same width.
                    for i,(a,b) in enumerate(zip(ops,ops[1:])):
                        if a!=b and len(canonical(a))==len(canonical(b)):
                            ops[i],ops[i+1]=b,a
                            order.append(cosine(direction(rec),direction(canonical(obj))))
                            break
            # Exact record identities, independent of encounter frequency in repeated layouts.
            for d in p['domains'][::2]:
                menu=sorted({p['records'][i-3] for i in d if i>=3})
                key=tuple(menu)
                if key in real:continue
                real[key]=[cosine(direction(a),direction(b)) for i,a in enumerate(menu) for b in menu[i+1:]]
    def summary(nums):
        return dict(count=len(nums),mean=statistics.mean(nums) if nums else None,
                    pairs_over_099=sum(v>=.99 for v in nums),near_unit_cosine=sum(abs(1-v)<1e-12 for v in nums))
    report=dict(actual_unique_menus=len(real),actual_within_menu_pairs=summary([c for vs in real.values() for c in vs]),
                diagnostic_instruction_swap=summary(order),diagnostic_observed_field_swap=summary(field))
    (root/'role-audit.json').write_text(json.dumps(report,indent=2))


if __name__=='__main__':audit(Path(sys.argv[1]))

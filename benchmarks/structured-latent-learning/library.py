"""Classify revalidated full-closure trajectories against the original CE witness of the same task."""
from collections import Counter
import gzip
import hashlib
import json
import sys
from pathlib import Path

import massive_train as m
from latent_delta_run import s


def compare(root,ck):
    m.torch.set_num_threads(1)
    net=m.ld.DeltaModel(m.donor()[0]).eval();net.load_state_dict(m.torch.load(ck,weights_only=False)['model'])
    refs={};seen=set();counts=Counter()
    def signature(final):
        return s.t.gen.digest(sorted(s.t.gen.digest(v) for v in final))
    with m.torch.no_grad(),gzip.open(root/'trace-library.jsonl.gz','wt') as out:
        for r in map(json.loads,gzip.open(root/'expansion.jsonl.gz','rt')):
            x=r['x'];p=m.location(x)
            key=m.ld.canonical([str(p),x['x']])
            if key not in refs:
                with m.open_world(p,binary=m.LIB) as env:
                    ref=m.episode(net,env,x,m.base_catalog(p),1,0,guide=x['tape'],retain=False,event_mode='unified_query')
                assert signature(ref['receipt']['final'])==x['final']
                refs[key]=(ref['reward'],ref['tape'],ref['choices'])
            reward,tape,choices=refs[key]
            if signature(r['receipt']['final'])!=x['final']:
                counts['incomplete']+=1;continue
            gain=r['reward']['ticks']-reward['ticks']
            key=hashlib.sha256(m.ld.canonical([key,r['choices']]).encode()).hexdigest()
            if key in seen:counts['duplicate']+=1;continue
            seen.add(key)
            if gain<0:counts['lower_return']+=1;continue
            if m.ld.canonical(choices)==m.ld.canonical(r['choices']):counts['same_trace']+=1;continue
            # Equal-return alternatives must also have a different signed execution.
            if not gain and r['tape']==tape:counts['same_execution']+=1;continue
            kind='strictly_better' if gain>0 else 'equal_alternative'
            counts[kind]+=1
            out.write(json.dumps(dict(digest=key,kind=kind,gain=gain,teacher=reward,row=r))+'\n')
    (root/'trace-library-counts.json').write_text(json.dumps(counts,indent=2))


if __name__=='__main__':compare(Path(sys.argv[1]),Path(sys.argv[2]))

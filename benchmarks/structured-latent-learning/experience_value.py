"""Evaluate branch receipts against the unassisted parent, and the independent task closure."""
from collections import Counter
import gzip
import json
import sys
from pathlib import Path

import massive_train as m
from latent_delta_run import s
from eggfuse.ripsat.native import capture_session
from reference_graph import reference,supported


def verify(out,checkpoint=None):
    m.torch.set_num_threads(1)
    net=m.ld.DeltaModel(m.donor()[0]).eval()
    net.load_state_dict(m.torch.load(checkpoint or m.CK,weights_only=False)['model'])
    programs={};parents={};summary={}
    def terminal(r):
        return s.t.gen.digest(sorted(s.t.gen.digest(v) for v in r))
    with m.torch.no_grad(),gzip.open(out/'experience-value.jsonl.gz','wt') as ledger:
        for category in ('','fused'):
            counts=Counter()
            for r in map(json.loads,gzip.open(out/category/'expansion.jsonl.gz','rt')):
                x=r['x'];program=m.location(x);cat=m.base_catalog(program)
                key=m.ld.canonical([str(program),x['x']])
                if key not in programs:
                    with capture_session(None,program,out/'capture.frames') as cap:
                        ref=cap(x['x'])
                    if 'error' in ref or not ref['changed'] or ref['changed'][-1]:raise ValueError('unverified saturation')
                    final=ref['final'];terms=reference(final)
                    expected=terminal(final)
                    if 'final' in x and x['final']!=expected:raise ValueError('wrong reference')
                    programs[key]=(expected,terms-supported(x['x'],terms))
                expected,goals=programs[key]
                pk=(key,r['prefix_seed'])
                if pk not in parents:
                    with m.open_world(program,binary=m.LIB) as env:
                        par=m.episode(net,env,x,cat,1,r['prefix_seed'],retain=False,event_mode='unified_query')
                    parents[pk]=(par['reward'],terminal(par['receipt']['final']),len(supported(par['receipt']['final'],goals)),par['choices'])
                reward,prior,h,parent_choices=parents[pk]
                assert m.ld.canonical(parent_choices[:r['cut']])==m.ld.canonical(r['choices'][:r['cut']])
                child=terminal(r['receipt']['final'])
                gain=r['reward']['ticks']-reward['ticks']
                delta=len(supported(r['receipt']['final'],goals))-h
                counts['retained']+=1
                counts['greater_coverage']+=delta>0
                counts['closure_complete']+=child==expected
                counts['strict_same_complete_higher_return']+=child==prior==expected and gain>0
                ledger.write(json.dumps(dict(category=category or 'original',state=r['state'],parent_ticks=reward['ticks'],gain=gain,
                        parent_complete=prior==expected,child_complete=child==expected,additional_reference_terms=delta,
                        reference_size=len(goals)))+'\n')
            summary[category or 'original']=counts
    (out/'experience-value.json').write_text(json.dumps(summary,indent=2))


if __name__=='__main__':verify(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)

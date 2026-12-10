"""Run a reference-informed offline teacher in each restored Native world."""
import argparse
from collections import deque
import gzip
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from eggfuse.ripsat.native import capture_session
from end_closure import graph, visible
from end_native_completion import closure_guards, same_result
from exploration_nodes import key
from exploration_rloo import LiveBake, NativePrefix, base_catalog, episode, init_binding, open_world, torch


def address(parent):
    return parent['address']['token'],parent['address']['op'],parent['version']


class Teacher:
    def __init__(self, reference):
        names=visible(reference['frames'])
        self.targets=[]
        for q in reference['requests']:
            results=[name for (t,_,_),name in names.items() if t==q['token']]
            if not results:
                continue
            assert len(results)==1
            self.targets.append((q['rule'],[names[address(p)] for p in q['parents']],results[0]))
        assert len({out for _,_,out in self.targets})==len(reference['final'])-len(reference['initial'])
        self.parents=deque()
        self.planned=set()
        self.run=None

    def __call__(self, domain, frames, tape, scopes):
        if domain[0][0]=='submit':
            return ('submit',0)
        if self.parents:
            return ('port',self.parents.popleft())
        run=frames[-1]['run']
        if run!=self.run:
            self.run=run
            self.planned.clear()
        live={name:ref for ref,name in visible(frames).items()}
        for rid,inputs,out in self.targets:
            if out in live or out in self.planned or ('recipe',rid) not in domain:
                continue
            if all(name in live for name in inputs):
                self.parents.extend(live[name] for name in inputs)
                self.planned.add(out)
                return ('recipe',rid)
        return ('submit' if any(q['run']==run for q in tape) else 'end',0)


def measure(file,library,net,tmp):
    st=json.loads(gzip.decompress(file.read_bytes()))
    src=st['source']
    prefix=NativePrefix(**st['prefix'])
    p=prefix.open()
    path=Path(src['program'])
    doc=json.loads(path.read_bytes())
    # These programs have singleton constructor classes, one constructed row per primitive.
    assert all(closure_guards(doc,4).values()) and not p['registry']
    assert all(sum(e['op']=='let' for e in r['effects'])==1 for r in doc['recipe']['rules'])
    with capture_session(None,path,tmp/'frames') as capture:
        reference=capture(p['initial'])
    expected=graph(reference['final'])
    assert expected is not None and reference['changed'][-1] is False
    paid=len(p['tape'])
    os.environ['CEM_STRICT_PREFIX_PAID']=str(paid)
    def replay(choices):
        def fresh():
            return open_world(path,binary=library)
        with fresh() as env:
            return episode(net,env,dict(x=p['initial']),base_catalog(path),1,src['seed'],
                       choices=choices,prefix=prefix,bake=LiveBake(lambda:doc,fresh),
                       event_mode='unified_query',retain=False,evidence_only=True,trace_public=True)
    baseline=replay([('end',0)])
    for field in ('counts','credit','layout','final'):
        assert baseline['receipt'][field]==st['baseline']['receipt'][field]
    assert baseline['reward']==st['baseline']['reward']
    before=graph(baseline['receipt']['final'])
    assert before is not None and set(before)<=set(expected)
    teacher=replay(Teacher(reference))
    offset=teacher['suffix_offset']
    suffix=teacher['choices'][offset:]
    check=replay(suffix)
    same_result(check,teacher)
    assert check['pubs']==teacher['pubs'] and check['public_decisions']==teacher['public_decisions']
    assert teacher['tape'][:paid]==p['tape'] and len(teacher['tape'])<=16
    actual=graph(teacher['receipt']['final'])
    assert actual is not None and set(before)<=set(actual)<=set(expected)
    return dict(state=f'{file.parent.name}/{file.name}',program=str(path),prefix=prefix.checksum,
                suffix=suffix,signed=teacher['tape'][paid:],reference_hash=key(expected),actual_hash=key(actual),
                reference_rows=len(expected),before_rows=len(before),actual_rows=len(actual),paid_before=paid,
                paid_after=len(teacher['tape']),full=actual==expected,ended=suffix[-1][0]=='end',
                primitive_budget_insufficient=len(expected)-len(before)>16-paid,
                before_reward=baseline['reward'],after_reward=teacher['reward'],credit=teacher['receipt']['credit'],
                publications_hash=key(teacher['pubs']),replayed=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('states','library','output'):
        parser.add_argument(arg,type=Path)
    a=parser.parse_args()
    torch.set_num_threads(1)
    net=init_binding('B')
    start=perf_counter()
    with TemporaryDirectory() as tmp,gzip.open(a.output,'wt') as out:
        for f in sorted(a.states.glob('*/*.gz')):
            row=measure(f,a.library,net,Path(tmp))
            out.write(json.dumps(row)+'\n')
    print('seconds',perf_counter()-start)

"""Replay selected DAGs with real Native requests, then compare fresh expansion."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import round_train as t

os.environ.update(CEM_BAKE_MEMBERS='dynamic', CEM_ROOT_CREDIT='1')
net=t.model(208,71)
archive=Path(sys.argv[1])
out=Path(sys.argv[2])
x=json.loads((archive/'three-independent-witnesses.json').read_bytes())[0]
job=t.WorldRequest(Path(x['program']),x['initial'],x['world'],bake=True,trace_public=True)
submit=[('submit',0)]
end=[('end',0)]

def apply(rule,*refs):
    return [('recipe',rule)]+[('port',(p,1,v) if p>0 else (p,0,v)) for p,v in refs]

def compose(*members):
    return [('compose',0)]+[('cell',k) for k in members]+[('commit',0)]

def replay(actions):
    row=t.world(net,job,actions)
    assert row['choices']==actions
    return row

def compare(name,history,selected,boundary,explicit,index=4):
    results={}
    os.environ['CEM_COMPOSE_ARM']='A'
    plan=history+[('begin',0)]+[('cell',i) for i in selected]+[('commit',0)]+end
    def old_policy(labels,*unused):
        if ('begin',0) in labels and plan[0][0]!='begin':
            return ('submit',0)
        return plan.pop(0)
    old=t.world(net,job,old_policy)
    results['old'] = dict(registrations=old['registrations'],reason=old['certificates'][-1].get('rejection'))
    if old['registrations']:
        plan=history+[('begin',0)]+[('cell',i) for i in selected]+[('commit',0)]+apply(index,*(boundary*2 if name=='join' else boundary))+end
        direct=t.world(net,job,old_policy)
        results['old'].update(reward=direct['reward'],receipt=direct['receipt'])
    os.environ['CEM_COMPOSE_ARM']='E'
    for order in (selected,selected[::-1]):
        actions=history+compose(*order)
        witness=replay(actions+end)
        cert=witness['certificates'][-1]
        if not witness['registrations']:
            raise AssertionError((name,cert.get('rejection')))
        assert witness['receipt']['final']==replay(history+end)['receipt']['final']
        higher=replay(actions+apply(index,*boundary)+end)
        expanded=replay(history+explicit+end)
        assert higher['receipt']['final']==expanded['receipt']['final'],name
        assert higher['reward']['effective']==expanded['reward']['effective']
        assert higher['receipt']['layout']['counts']['completed_layouts']
        assert higher['reward']['effective']>witness['reward']['effective']
        if 'certificate' in results:
            assert results['certificate']['scope']['layout']==cert['scope']['layout']
        results.update(certificate={k:v for k,v in cert.items() if k!='pointer'})
        for key,row in [('registered',witness),('invocation',higher),('expanded',expanded)]:
            results[key]={k:row[k] for k in ('tape','receipt','reward','choices','registrations','pubs')}
    print(name,cert['scope']['layout'],higher['reward'],flush=True)
    (out/(name+'.json')).write_text(json.dumps(results))

os.environ['CEM_COMPOSE_ARM']='E'
a=apply(1,(-5,0))
b=apply(0,(1,1))
c=apply(2,(1,1),(-9,0))
new=apply(1,(-3,0))
compare('chain',a+submit+b+submit,[1,2],[(-3,0)],new+submit+apply(0,(3,3)))
from copy import deepcopy
from autonomous_bake.compose_apply import Published, ApplyRef, Unsupported
chain=json.loads((out/'chain.json').read_text())['invocation']
with t.open_world(job.program,binary=t.LIB) as env:
    plain=chain['tape'][:2]
    direct,_=env(job.initial,plain,[],report_layout_origins=True)
    renamed=deepcopy(plain)
    renamed[0]['token']=40
    renamed[1]['token']=50
    renamed[1]['parents'][0]['address']['token']=40
    other,_=env(job.initial,renamed,[],report_layout_origins=True)
    assert direct['final']==other['final']
    bad=deepcopy(plain)
    bad[1]['parents'][0]['version']=0
    stale,_=env(job.initial,bad,[],report_layout_origins=True)
    assert stale['counts']['accepted']<direct['counts']['accepted']
    assert stale['final']!=direct['final']
    (out/'identity.json').write_text(json.dumps(dict(original=direct,renamed=other,stale=stale)))
world=object()
bank=Published(chain['tape'],{1:(None,(None,None,[1,2])),2:(None,(None,None,[2]))},world)
for invalid in [[bank.refs[1]]*2,[bank.refs[1],bank.refs[2]],[ApplyRef(object(),0),bank.refs[2]],[ApplyRef(world,2),bank.refs[1]]]:
    try:bank.resolve(invalid)
    except Unsupported:continue
    raise AssertionError(invalid)
compare('fork',a+submit+b+c+submit,[1,2,3],[(-3,0),(-9,0)],new+submit+apply(0,(4,3))+apply(2,(4,3),(-9,0)))
compare('shared',a+new+submit+b+c+submit,[3,4],[(2,1),(-9,0)],apply(0,(2,1))+apply(2,(2,1),(-9,0)))

compare('disconnected',a+new+submit,[1,2],[(-1,0),(-7,0)],apply(1,(-1,0))+apply(1,(-7,0)))
# A second selection in the same Run, following an already signed pending request.
double=replay(a+new+submit+b+c+submit+compose(1,3,4)+apply(1,(-1,0))+compose(3,4)+end)
assert double['certificates'][-1]['rejection']=='source precedes the current dynamic catalogue generation'
recursive=json.loads((archive/'recursive-training-witness.json').read_bytes())
job=t.WorldRequest(Path(recursive['program']),recursive['initial'],913018,bake=True,trace_public=True)
history=apply(0,(-7,0))+apply(0,(-1,0))+submit+apply(1,(1,1))+submit+apply(2,(3,2))+submit
history+=compose(3,4)+apply(0,(-5,0))+submit+apply(3,(5,4))+submit+apply(0,(-7,0))+submit
nested=replay(history+compose(5,6)+apply(4,(-3,0))+submit+submit+end)
assert nested['receipt']['final']==recursive['receipt']['final']
assert nested['reward']['effective']==recursive['reward']['effective']
print('nested',nested['registrations'])

import subprocess
binary=Path.home()/'.codex-minato/worktrees/21ee/egg_layout/target/debug/examples/compile_local_source'
if not (out/'diamond-compiled/program.json').exists():
    subprocess.run([binary,'compile','--source',Path(__file__).with_name('diamond.egg'),'--output',out/'diamond-compiled'],check=True)
(out/'teacher-initial.json').write_text(json.dumps(x['initial']))
job=t.WorldRequest(out/'diamond-compiled/program.json',x['initial'],7111184,bake=True,trace_public=True)
left=apply(1,(1,1))
right=apply(2,(1,1))
join=apply(3,(2,2),(3,2))
outside=replay(apply(0,(-1,0))+submit+left+right+submit+join+submit+compose(1,2)+end)
failure=outside['certificates'][-1].get('rejection')
assert not outside['registrations'] and failure, failure
print('outside consumer',failure)
(out/'outside.json').write_text(json.dumps(dict(tape=outside['tape'],reason=failure,receipt=outside['receipt'])))
compare('diamond',apply(0,(-1,0))+submit+left+right+submit+join+submit,[1,2,3,4],[(-3,0)],
        apply(0,(-3,0))+submit+apply(1,(5,4))+apply(2,(5,4))+submit+apply(3,(6,5),(7,5)),5)
base=sum((apply(0,(-i,0)) for i in [1,3,5,7]),[])
pair=base+left+right+submit
compare('join',pair+apply(3,(5,2),(6,2))+submit,[5,6,7],[(2,1)],apply(1,(2,1))+apply(2,(2,1))+submit+apply(3,(8,4),(9,4)),5)
first=pair+compose(5,6)+apply(5,(2,1))+submit
child=2**61
second=first+apply(3,(7,3),(child,3))+submit+compose(7,8)+apply(6,(3,1))+submit+submit
third=second+[('recipe',4),('port',(child+2,2,6))]+submit+compose(9,10)
check=replay(third+end)
print('three levels',check['registrations'],check['receipt']['counts'],[c.get('rejection') for c in check['certificates']])
assert len(check['registrations'])==3
h3=replay(third+apply(7,(4,1))+submit+submit+end)
plain=replay(second+[('recipe',4),('port',(child+2,2,6))]+submit+
             apply(1,(4,1))+apply(2,(4,1))+submit+apply(3,(11,8),(12,8))+submit+
             [('recipe',4),('port',(13,2,9))]+end)
assert h3['receipt']['final']==plain['receipt']['final']
assert h3['reward']['effective']==plain['reward']['effective']==check['reward']['effective']+4
print(h3['reward'],plain['reward'])
(out/'h3.json').write_text(json.dumps({name:{k:row[k] for k in ('tape','receipt','reward','choices','registrations','pubs')} for name,row in [('registered',check),('invocation',h3),('expanded',plain)]}))

if len(sys.argv)>3:
    t.LIB=Path(sys.argv[3])
    os.environ['CEM_PUBLICATION_FENCES']='1'
    import subprocess
    schedule = Path(__file__).with_name('diamond.egg').read_text().replace('(saturate (run))',' '.join(['(run)']*12))
    (out/'gap.egg').write_text(schedule)
    binary=Path.home()/'.codex-minato/worktrees/21ee/egg_layout/target/debug/examples/compile_local_source'
    if not (out/'gap-explicit/program.json').exists():subprocess.run([binary,'compile','--source',out/'gap.egg','--output',out/'gap-explicit'],check=True)
    job=t.WorldRequest(out/'gap-explicit/program.json',x['initial'],7111184,bake=True,trace_public=True)
    gap=apply(0,(-1,0))+submit+apply(0,(-5,0))+submit+left+submit
    compare('gap',gap,[1,3],[(-3,0)],apply(0,(-3,0))+submit+submit+apply(1,(4,4)),5)

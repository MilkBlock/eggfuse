"""Launch the paired arms under the existing training/run environment."""
import os
import json
import sys
from pathlib import Path
from types import FunctionType,MethodType
from copy import copy
import subprocess

here=Path(__file__).resolve()
sys.path[:0]=[str(here.parent),str(here.parents[1])]
import parallel_round as driver
import round_train
import audit
import teacher
import latent_live_bake
from autonomous_bake import trace_boundary


def archived_registration(self,*args):
    old=copy(self)
    old.cache=None
    old.certify=MethodType(old_dispatch,old)
    return old.register(*args)


if __name__=='__main__':
    # Only archived prefix actions use the original, revision-pinned certifier.
    repo=Path(trace_boundary.__file__).resolve().parents[1]
    source=subprocess.check_output(['git','-C',str(repo),'show',
                                    'f8d2c81^:autonomous_bake/trace_boundary.py'],text=True)
    scope=vars(trace_boundary).copy()
    exec('def certify('+source.split('def certify(',1)[1],scope)
    old_dispatch=FunctionType(latent_live_bake.LiveBake.certify.__code__,
                              dict(vars(latent_live_bake),certify=scope['certify']))
    latent_live_bake.LiveBake.register_archived=archived_registration
    original=driver.sample
    def recorded(*args):
        jobs,rows=original(*args)
        audit.log_rows(jobs,rows,'train')
        return jobs,rows
    driver.sample=recorded
    if sys.argv[1]!='worker':
        protocol,folder=sys.argv[1:3]
        if protocol not in ('scope','fixed','dynamic','off'):raise ValueError(protocol)
        folder=Path(folder).resolve()
        os.environ.update(CEM_BAKE_MEMBERS=protocol,CEM_ARM_RESULTS=str(folder),CEM_WORKER_ENTRY=str(here))
    if os.environ['CEM_BAKE_MEMBERS']!='scope':
        driver.corpus=teacher.corpus
    elif os.environ.get('CEM_ROOT_CREDIT')=='1':
        def archived_corpus(net):
            credit=os.environ.pop('CEM_ROOT_CREDIT')
            try:
                return round_train.corpus(net)
            finally:
                os.environ['CEM_ROOT_CREDIT']=credit
        driver.corpus=archived_corpus
    if sys.argv[1]=='worker':
        driver.worker(Path(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4]))
    elif len(sys.argv)>3 and sys.argv[3]=='eval':
        import snapshot_student_trial as trial
        original_eval=trial.rollout
        def evaluated(net,jobs,**kwargs):
            rows=original_eval(net,jobs,**kwargs)
            audit.log_rows(jobs,rows,'panel')
            return rows
        trial.rollout=evaluated
        net=round_train.model(416,71)
        for i in range(1,17):
            os.environ['AUDIT_R']=str(i)
            net.load_state_dict(driver.torch.load(folder/f'working-{i:02d}.pt',weights_only=False)['model'])
            result=round_train.timed_eval(net)
            expected=json.loads((folder/f'round-{i:02d}.json').read_text())
            assert result['worlds']==expected['after_rl']['worlds']
    else:
        driver.main(folder,int(sys.argv[3]) if len(sys.argv)>3 else 16,8)

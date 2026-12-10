from pathlib import Path
import sys,os,tempfile
root=Path.home()/'Library/Application Support/CEMResearch/short-segment-e'
sys.path[:0]=[str(root),str(root/'autonomous_bake'),str(root/'full_lesson')]
import cem_v11,autonomous_bake
cem_v11.__path__.insert(0,str(root/'cem_v11'))
autonomous_bake.__path__=[str(root/'autonomous_bake')]+list(autonomous_bake.__path__)
tempfile.tempdir='/private/tmp'
sys.path.remove(str(root/'autonomous_bake'));sys.path.remove('/Volumes/EggFuseWorkspace/transformer-cem-transformer-v1/autonomous_bake');import data;sys.path.insert(0,str(root/'autonomous_bake'))
import autonomous_bake as ab; ab.__path__=list(ab.__path__)[1:]+[str(root/'autonomous_bake')]
ab.__path__.insert(0,"/Volumes/EggFuseWorkspace/worktrees/infra-scaling-v4/autonomous_bake");from autonomous_bake import physical_budget;ab.__path__.pop(0)
from fcd_train import native_loss,torch,init_binding,atomic
import json,gzip
torch.set_num_threads(1)
import runpy
entry=sys.argv.pop(1)
runpy.run_path(str(root/'autonomous_bake'/entry),run_name='__main__')

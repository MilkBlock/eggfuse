from experiments.unified_bake.report import *
from experiments.unified_bake.ablation import frozen_layout
from ripsat_small_v3.structural_training import entry
torch.set_num_threads(1)
P=Path('/Volumes/EggFuseOutputs/research/unified-bake-page-v2')
_,worlds=load(P/'data/old.jsonl.gz',P/'data/pairs-all.jsonl.gz');w=worlds['test'][15]
with ExitStack() as stack:
    audit=stack.enter_context(receiver(binary=BINARY))
    live=stack.enter_context(receiver(binary=Path('/Volumes/EggFuseOutputs/unified-native/target/release/math-higher-worker'),dynamic=True))
    tmp=stack.enter_context(tempfile.TemporaryDirectory());teacher=bounded_teacher(tmp)
    initial=w['initial'];_,fs=audit(initial,[],[])
    def tup(x):return tuple(map(tup,x)) if isinstance(x,list) else x
    cells,_=import_receipts('imports',tup(w['source_roots']),next(public_frames(fs)))
    saved=InputManifest(publication_id(fs[0]),tuple((c.owner,c.schema,r.inputs,r.outputs[0,0]) for c,r in cells.items()))
    for seed in [71,113]:
        m=model().eval();m.load_state_dict(torch.load(P/f'C-s{seed}-page-v2/weights.pt',map_location='cpu')['model'])
        ep=unified_episode(m,UnifiedSession(menu((),True),saved,CATALOG,thinking=True),initial,live,SaturationBake(CATALOG,audit,teacher),seed=322)
        act=next(a for p in ep['pages'] for a in p['actions'] if 'certificate' in a)
        layout=act['certificate']['verified_layout']; e=entry(CATALOG,frozen_layout(layout),native_layout=0)
        q=next(q for q in ep['tape'] if 'graph' in q)
        rc,f=audit(initial,ep['tape'],[layout],report_layout_origins=True)
        rows=next(f for f in public_frames(f) if f['run']==q['run'])['updates']
        print(json.dumps(dict(seed=seed,interface=e.boundary,actual=[next(r for a,r in rows if a==p['address']) for p in q['graph']['boundary']],query=q,layout=layout)))

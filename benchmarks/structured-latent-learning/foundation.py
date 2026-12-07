"""Run inside the audited latent_foundation_train environment. Shares immutable compiled shards."""
import argparse
from pathlib import Path
from types import MethodType

import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))

import latent_foundation_train as foundation
from structured_rows import ordered_records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('mode',choices=['train','native','dev','final','graph-dev','graph-final','cost','wall'])
    parser.add_argument('cells',type=int)
    parser.add_argument('--width',type=int,choices=(128,256))
    parser.add_argument('--representation',choices=('hash','ordered'))
    args = parser.parse_args()
    foundation.safe()
    volume = Path('/Volumes/EggFuseWorkspace')
    if not volume.is_mount() or not args.root.resolve().is_relative_to(volume):
        raise ValueError('expected mounted research volume')
    args.root.mkdir(exist_ok=True)
    manifest = args.root/'manifest.json'
    if not manifest.exists():
        manifest.symlink_to(foundation.OUT/'manifest.json')
    foundation.OUT = args.root
    import json
    config_path=args.root/'representation.json'
    if config_path.exists():
        config=json.loads(config_path.read_text())
        if args.width and args.width!=config['width'] or args.representation and args.representation!=config['representation']:
            raise ValueError('configuration mismatch')
    else:
        config=dict(width=args.width or 128,representation=args.representation or 'ordered')
        config_path.write_text(json.dumps(config))
    width=config['width']
    if width==256:
        original_features=foundation.ld.features
        from functools import lru_cache
        import torch.nn.functional as nnf
        @lru_cache(8192)
        def widened(text):
            return nnf.pad(original_features(text),(0,128))
        foundation.ld.features=widened
    init = foundation.init
    def structured(arm):
        model = init(arm) if width==128 else foundation.ld.DeltaModel(foundation.scratch.fresh(width,1,113)[0]).eval()
        if config['representation']=='ordered':
            model.records = MethodType(ordered_records,model)
        return model
    foundation.init = structured
    track = foundation.track
    def register(folder,cfg):
        cfg.update(config,hash_buckets=128)
        return track(folder,cfg)
    foundation.track = register
    if args.mode=='train':
        foundation.train('E',args.cells)
    elif args.mode=='wall':
        from inference_budget import run
        run(foundation,args.root/'E'/f'mark-{args.cells}.pt')
    elif args.mode=='cost':
        import latent_foundation_cost as cost
        cost.OUT=args.root
        cost.measure('E')
    elif args.mode.startswith('graph-'):
        from coverage_panel import evaluate
        evaluate(foundation,args.root/'E'/f'mark-{args.cells}.pt',args.mode.split('-')[1])
    else:
        import latent_foundation_eval as evaluator
        evaluator.OUT=args.root
        evaluator.evaluate('E',args.cells,args.mode)


if __name__=='__main__':
    main()

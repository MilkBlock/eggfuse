"""Export actual optimizer observations and independent Native panel points."""
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ARMS={'Hash 128':'','Ordered 128':'ordered','Hash 256':'hash256','Ordered 256':'ordered256'}


def rows(p):
    return [json.loads(s) for s in p.read_text().splitlines() if s.endswith('}')]


def save(fig,path):
    tmp=path.with_suffix('.tmp.png')
    fig.savefig(tmp,dpi=145,bbox_inches='tight');tmp.replace(path);plt.close(fig)


def figures(root):
    fig,axes=plt.subplots(2,2,figsize=(11,7.7),layout='constrained')
    index=['# Learning curves','',
           'Foundation training CE is the mean of each block of 64 measured updates. Markers are measured checkpoints. All scores use a complete public action domain.','',
           '|Run|Live MLflow|Curve|Raw measurements|','|---|---|---|---|']
    def link(folder,title,plot):
        rid=(folder/'run-id').read_text().strip()
        index.append(f'|{title}|[MLflow](http://127.0.0.1:6100/#/experiments/16/runs/{rid})|[Figure](<{root/plot}>)|[Ledger](<{folder/"curve.jsonl"}>)|')
    for label,sub in ARMS.items():
        folder=root/sub/'E';curve=rows(folder/'curve.jsonl')
        groups=[curve[i:i+64] for i in range(0,len(curve),64)]
        line,=axes[0,0].plot([g[-1]['cells'] for g in groups],[sum(r['train_ce'] for r in g)/len(g) for g in groups],label=label)
        dev={int(p.stem.split('-')[-1]):json.loads(p.read_text()) for p in folder.glob('dev-*.json')}
        if not sub:
            donor=Path('/Volumes/EggFuseWorkspace/latent-delta-foundation-v1/E')
            dev.update({int(p.stem.split('-')[-1]):json.loads(p.read_text()) for p in donor.glob('dev-*.json')})
        dev=dict(sorted(dev.items()))
        for ax,k in [(axes[0,1],'validation_ce'),(axes[1,0],'effective'),(axes[1,1],'ticks')]:
            ax.plot(list(dev),[v[k] for v in dev.values()],marker='o',color=line.get_color())
        link(folder,label,'foundation-curves.png')
    for ax,title in zip(axes.flat,['Training CE (nats / action)','Development CE (nats / action)','Native effective operations / 24 starts','Net return (ticks / 24 starts)']):
        ax.set(title=title,xlabel='Cumulative supervised paid Cells');ax.grid(alpha=.2)
    axes[0,0].legend();fig.suptitle('Latent Delta E Foundation | WF | same Cell exposure and optimizer schedule')
    save(fig,root/'foundation-curves.png')
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),layout='constrained')
    for label,sub in ARMS.items():
        folder=root/sub/'E';samples=json.loads((folder/'sampled-flops.json').read_text())
        rate=sum(v['flops'] for v in samples)/sum(v['cells'] for v in samples)/1e9
        curve={r['cells']:r for r in rows(folder/'curve.jsonl')}
        points=[]
        for path in folder.glob('coverage-dev-*.json'):
            n=int(path.stem.split('-')[-1]);rs=json.loads(path.read_text())
            points.append((n*rate,curve[n]['elapsed'],sum(r['covered'] for r in rs)/sum(r['goals'] for r in rs)))
        for i,ax in enumerate(axes):
            points.sort()
            ax.plot([p[i] for p in points],[p[2] for p in points],marker='o',label=label)
    for ax,title in zip(axes,['Estimated cumulative training GFLOPs','Measured cumulative learner seconds']):
        ax.set(xlabel=title,ylabel='Fraction of 22 development reference goals');ax.grid(alpha=.2)
    axes[0].legend();fig.suptitle('Unassisted graph coverage | measured checkpoints | one training seed')
    save(fig,root/'compute-coverage.png')
    for name,branches in [('rl',['net','coverage','graph-net','graph-coverage']),('multi',['multi-single','multi-set','multi-weighted','multi-conditional'])]:
        fig,axes=plt.subplots(2,2,figsize=(11,7.7),layout='constrained')
        for branch in branches:
            folder=root/branch
            curve=rows(folder/'curve.jsonl')
            dev=sorted((int(p.stem.split('-')[1]),json.loads(p.read_text())) for p in folder.glob('dev-*.json'))
            line,=axes[0,0].plot([v['step'] for v in curve],[v['objective'] for v in curve],label=branch)
            axes[0,1].plot([v['step'] for v in curve],[v.get('effective',v.get('train_ce')) for v in curve],color=line.get_color())
            for ax,k in [(axes[1,0],'dev_ticks'),(axes[1,1],'dev_effective')]:
                ax.plot([n for n,r in dev],[r[k] for n,r in dev],color=line.get_color(),marker='o')
            link(folder,branch,name+'-curves.png')
        for ax,title in zip(axes.flat,['Training objective','Native operations / batch' if name=='rl' else 'Reference CE (nats / action)','Net ticks / 64 starts','Effective operations / 64 starts']):
            ax.set(title=title,xlabel='Optimizer updates');ax.grid(alpha=.2)
        axes[0,0].legend(fontsize=8);fig.suptitle('Matched '+('RLOO | 32 trajectories per update' if name=='rl' else 'CE | 8 complete experiences per update')+' | unsmoothed observations')
        save(fig,root/(name+'-curves.png'))
    long=root/'post-foundation'
    if long.exists():
        fig,axes=plt.subplots(2,2,figsize=(11,7.5),layout='constrained')
        have=False
        for name in ('graph-net','graph-coverage'):
            folder=long/name
            if not (folder/'curve.jsonl').exists():continue
            series=rows(folder/'curve.jsonl')
            if not series:continue
            have=True
            dev=sorted((int(p.stem.split('-')[-1]),json.loads(p.read_text())) for p in folder.glob('dev-*.json'))
            line,=axes[0,0].plot([r['step'] for r in series],[r['objective'] for r in series],label=name,lw=.7)
            axes[0,1].plot([r['step'] for r in series],[r['effective'] for r in series],color=line.get_color(),lw=.7)
            for ax,k in [(axes[1,0],'dev_covered'),(axes[1,1],'dev_ticks')]:
                ax.plot([n for n,r in dev],[r[k] for n,r in dev],marker='o',color=line.get_color())
            link(folder,'500K donor '+name,'post-foundation-rl.png')
        if have:
            for ax,title in zip(axes.flat,['RLOO objective','Native operations / 32 rollouts','Covered reference goals / 228','Native net ticks / 64 rollouts']):
                ax.set(title=title,xlabel='Optimizer updates');ax.grid(alpha=.2)
            axes[0,0].legend();fig.suptitle('RLOO from 500K Hash128 | unsmoothed training | measured evaluation points')
            save(fig,root/'post-foundation-rl.png')
        else:plt.close(fig)
    (root/'RUNS.md').write_text('\n'.join(index)+'\n')


if __name__=='__main__':figures(Path(sys.argv[1]))

"""Render paired Native evidence. One row per trained model and eval panel."""
import csv, gzip, json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

root=Path(sys.argv[1])
out=root/'figures'
out.mkdir(exist_ok=True)
def read(p):
    with (gzip.open(p) if p.suffix=='.gz' else p.open()) as f:return json.load(f)
def save(fig,name,title):
    fig.suptitle(title,fontweight='bold')
    fig.tight_layout(rect=[0,0,1,.93])
    for ext in ['svg','pdf','png']:fig.savefig(out/(name+'.'+ext),dpi=165)
    plt.close(fig)
def table(name,rows):
    with (out/(name+'.csv')).open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
plt.rcParams.update({'axes.spines.top':False,'axes.spines.right':False,'font.size':9})
colors=['#385879','#18a693','#e49130','#8a65ba','#c45555']
top=[]
for n in 'chain join diamond fork shared disconnected gap'.split():
    a=read(root/(n+'.json'))
    for key in ['old','invocation']:
        r=a[key]
        ok=bool(r['registrations'])
        top.append(dict(case=n,abi=key,registered=int(ok),executed=int(ok and bool(r['receipt']['layout']['counts']['completed_layouts'])),productive=int(ok and r['reward']['effective']>a['registered']['reward']['effective'])))
table('topology',top)
fig,axs=plt.subplots(1,3,figsize=(11,4))
for ax,k in zip(axs,['registered','executed','productive']):
    for i in range(2):ax.barh(np.arange(7)+.34*i,[r[k] for r in top[i::2]],.32,color=colors[i],label=['Legacy','DAG'][i])
    ax.set(yticks=np.arange(7)+.17,yticklabels=[r['case'] for r in top[::2]],xticks=[0,1],title=k.title(),xlim=(0,1.2))
axs[0].legend(loc='lower right')
save(fig,'01','Native topology probes   /   one fixture per shape, gap uses explicit schedule')
rows=[]; pairs=[]; curves=[]; panels={}
for folder in sorted(root.glob('w*-*')):
    if not (folder/'learning.json').exists():continue
    name=folder.name
    a=read(folder/'learning.json')
    assert a['version']==2
    t=a['totals']
    steps=[read(folder/f'round-{i:02}.json') for i in range(1,17)]
    for i,s in enumerate(steps,1):
        curves.append(dict(model=name,step=i,**{k:a['rounds'][str(i)].get(k,0) for k in ['attempts','commits','registrations','positive_complete','positive_edges','positive_nested']},regions=sum(w['regions'] for w in s['after_rl']['worlds'])))
    for path in sorted(folder.glob('*-16*.json.gz')):
        p=path.name.split('.')[0]
        data=read(path)
        worlds=data['worlds']; rr=data['receipts']
        assert len(rr)==len(worlds)==128 and all(w['seed']==r['seed'] for w,r in zip(worlds,rr))
        panels[name,p]=rr
        rows.append(dict(model=name,panel=p,params=steps[0]['params'],train_s=round(sum(s['seconds'] for s in steps),2),**{k:t.get(k,0) for k in ['attempts','registrations','calls','used','positive_complete','positive_edges','positive_nested','saved_slots']},**{k:sum(w[k] for w in worlds) for k in ['regions','all_goals','paid','effective']},exact=sum(int(r['exact']) for r in rr),productive=sum(r['positive'] for r in rr),decisions=sum(r['decisions'] for r in rr),rollout_s=data['rollout_s'],audit_s=data['audit_s']))
        rows[-1].update(regions_fraction=rows[-1]['regions']/512,
                        mean_coverage=sum(r['coverage'] for r in rr)/len(rr),
                        effective_per100=100*rows[-1]['effective']/max(1,rows[-1]['paid']),
                        eval_attempts=sum(r['attempts'] for r in rr),
                        eval_registered=sum(len(r['registrations']) for r in rr),
                        eval_calls=sum(r['calls'] for r in rr),
                        eval_domain_entries=sum(r['domains'] for r in rr),
                        eval_native=sum(r['reward']['native'] for r in rr),
                        eval_compile_s=sum(c.get('compile_s',0) for r in rr for c in r['certs']),
                        layouts=a['unique_layouts'],training_compile_s=t.get('compiler_s',0),
                        max_logp_error=max(s['logp_error'] for s in steps))
table('panels',rows); table('rounds',curves)
arms='ABCDE'
fig,axs=plt.subplots(2,4,figsize=(13,6))
for width,axes in zip([208,416],axs):
    for ax,k in zip(axes,['commits','registrations','positive_complete','positive_nested']):
        for arm,c in zip(arms,colors):
            ax.plot(range(1,17),np.cumsum([r[k] for r in curves if r['model']==f'w{width}-{arm}']),color=c,label=arm)
        ax.set(title=k.replace('_',' '),xlabel='Round',ylabel=f'w{width} cumulative')
    axes[0].legend(ncol=2)
save(fig,'02','Autonomous training suffixes   /   completed positive calls include independent steps')
def get(w,a,p):return next(r for r in rows if r['model']==f'w{w}-{a}' and r['panel']==p+'-16')
fig,axs=plt.subplots(2,2,figsize=(10,6))
for j,p in enumerate(['original','independent']):
    for ax,k in zip(axs[j],['regions','effective']):
        for i,w in enumerate([208,416]):
            ax.bar(np.arange(5)+i*.38,[get(w,a,p)[k] for a in arms],.37,label=str(w),color=colors[i])
        ax.set(title=p+' / '+k,xticks=np.arange(5)+.19,xticklabels=list(arms));ax.legend()
save(fig,'03','Round 16   /   128 unaided worlds per panel')
fig,axs=plt.subplots(1,2,figsize=(9,4))
for ax,p in zip(axs,['original','independent']):
    for a,c in zip(arms,colors):
        ax.plot([1,4],[get(w,a,p)['regions'] for w in [208,416]],'o-',color=c,label=a)
    ax.set(title=p,xticks=[1,4],xlabel='Approx. parameters (M)',ylabel='Regions / 512');ax.legend()
save(fig,'04','Two model sizes   /   one training seed')
for w in [208,416]:
    for p in ['original-16','independent-16']:
        for a in 'BCDE':
            for x,y in zip(panels[f'w{w}-A',p],panels[f'w{w}-{a}',p]):
                assert (x['seed'],x['initial'],x['program'])==(y['seed'],y['initial'],y['program'])
                if x['final']!=y['final']:continue
                for z,b in [(x,'A'),(y,a)]:
                    pairs.append(dict(width=w,panel=p,arm=a,side=b,seed=x['seed'],final=x['final'],exact=int(z['exact']),paid=z['reward']['paid'],decisions=z['decisions'],native=z['reward']['native'],session_ms=z['native']['runtime_s']*1000))
table('pairs',pairs)
fig,axs=plt.subplots(1,4,figsize=(13,4))
for ax,k in zip(axs,['paid','decisions','native','session_ms']):
    for i,b in enumerate(['A','variant']):
        ax.bar(np.arange(4)+.38*i,[np.mean([r[k] for r in pairs if r['arm']==a and (r['side']=='A')==(b=='A')]) for a in 'BCDE'],.36,color=colors[i],label=b)
    ax.set(title=k,xticks=np.arange(4)+.19,xticklabels=list('BCDE'));ax.legend()
save(fig,'05','Same initial and terminal hash   /   paired means incl. incomplete graphs   /   overlapping worker session times')
case=next(x for x in read(root/'w208-D-nested/productive.json.gz') if x['seed']==7115110)
assert case['cert']['members']==[4,7] and case['complete'] and case['changed']
fig,ax=plt.subplots(figsize=(11,4));ax.axis('off')
for j,(title,labels) in enumerate([('Autonomous   /   seed 7115110   /   2 effective operations',['arg0: Const\n-1 → -3','Apply 4\nR0 · Sin','Apply 7\nR1 · Sqrt','output\nSqrt(Sin(arg0))']),('Native fixture only   /   H3   /   17 effective operations in both traces',['arg0','H1\nR1 + R2','H2\nH1 + R3','H3\nH2 + R4'])]):
    y=.73-j*.5
    ax.text(.02,y+.17,title,fontweight='bold')
    for i,label in enumerate(labels):
        x=.1+i*.26
        ax.text(x,y,label,ha='center',va='center',bbox=dict(boxstyle='round,pad=.7',fc=colors[j],ec='none'),color='white')
        if i:ax.annotate('',(x-.105,y),(x-.17,y),arrowprops={'arrowstyle':'->'})
save(fig,'06','Evidence boundary   /   sampled composition and controlled recursion')

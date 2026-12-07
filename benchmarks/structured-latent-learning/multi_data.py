import collections
import gzip
import hashlib
import json
import sys
from pathlib import Path
import latent_foundation_train as f


def signature(*parts):
    return hashlib.sha256(json.dumps(parts,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def build(out):
    f.safe()
    xs=f.data()
    records=collections.defaultdict(list)
    def add(world,plan,pos,prefix,target,ret,origin,x,choice):
        domain,j=plan['labels'][pos]
        def ident(idx):
            return ('control',idx) if idx<3 else plan['records'][idx-3]
        options=[ident(idx) for idx in plan['domains'][domain]]
        # Require identical full action history, public events, context and current full domain.
        t=plan['positions'][pos]
        hist=[]
        for kind,idx,meter in plan['ops'][:t+1]:
            hist.append((kind,plan['events'][idx] if kind=='event' else ident(idx),meter))
        banks=[(i,[ident(idx) for idx in ix]) for i,ix in plan['blocks'] if i<=t]
        key=signature(world,prefix,hist,banks,options)
        records[key].append((target,j,ret,origin,plan,pos,world,x,prefix,choice))
    manifest=json.loads((f.OUT/'manifest.json').read_bytes())
    for filename,_ in manifest['shards']:
        for row in f.rows(filename):
            if 'plan' not in row:continue
            x=xs[row['i']];p=row['plan']
            if not x['tape']:continue
            guide=f.gz(f.ROOT/'tapes'/(row['key']+'.gz'))
            credits=dict(guide['receipt']['credit']['origins'])
            op=sum(credits.get(q['token'],0) for q in x['tape'] if q['parents'])
            if not op:continue
            ticks=1000*op-5*p['cells']-sum(len(a['domain']) for a in guide['actions'])
            initial=signature(str(f.location(x)),x['x'])
            kind=guide['actions'][0]['domain'][0]['kind']
            choice=(kind,x['tape'][0]['rule'] if kind=='recipe' else 0)
            add(initial,p,0,[],p['labels'][0][1],ticks,'teacher',x,choice)
    for sub in (out,out/'fused'):
        for r in map(json.loads,gzip.open(sub/'expansion.jsonl.gz','rt')):
            p=r['plan'];x=r['x'];initial=signature(str(f.location(x)),x['x'])
            credit=dict(r['receipt']['credit']['origins'])
            pos=0
            for q in r['tape']:
                while r['choices'][pos][0] in ('submit','end'):pos+=1
                stop=pos+1+len(q['parents'])
                if credit.get(q['token'],0):
                    for k in range(pos,stop):
                        add(initial,p,k,r['choices'][:k],p['labels'][k][1],r['reward']['ticks'],'search',x,r['choices'][k])
                pos=stop
    entries=[]
    for state,rs in records.items():
        targets=collections.defaultdict(set)
        for _,j,v,where,p,k,w,x,prefix,choice in rs:targets[j].add(v)
        if len(targets)<2:continue
        _,_,_,_,p,k,w,x,prefix,_=rs[0]
        entries.append(dict(state=state,world=w,plan=p,pos=k,targets=sorted(targets),returns={j:sum(v)/len(v) for j,v in targets.items()},
                            sources=sorted({v[3] for v in rs}),witnesses=len(rs),x=x,prefix=prefix,
                            choices={v[1]:v[-1] for v in rs}))
    with gzip.open(out/'multi-training.jsonl.gz','wt') as dst:
        for entry in entries:dst.write(json.dumps(entry)+'\n')
    print('contexts',len(records),'multi',len(entries),collections.Counter(len(x['targets']) for x in entries),flush=True)


if __name__=='__main__':build(Path(sys.argv[1]))

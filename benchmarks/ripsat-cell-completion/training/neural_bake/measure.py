import argparse,json
from collections import Counter
from functools import lru_cache
from pathlib import Path

def rows(folder,kind):
    for p in sorted(folder.glob(kind+'-*.jsonl')):
        with p.open() as f:
            yield from map(json.loads,f)

@lru_cache(None)
def rules(path):
    return [r['metadata']['name'] for r in json.loads(Path(path).read_bytes())['recipe']['rules']]

def region_reader(row):
    # The four-region panel seeds disjoint initial values with seed*100+2*r+j.
    base=(row['seed']-282691)*100
    eq={};port={}
    for pub in row.get('pubs',[]):
        fields=[e[2] for e in pub if e[0]=='observed_fields']
        for addr,_,vs in fields:
            if addr['token']<0 and vs and 'Int' in vs[0] and 0<=vs[0]['Int']-base<8:
                for v in vs:
                    if 'Eq' in v:eq[v['Eq']]=(vs[0]['Int']-base)//2
        for addr,ver,vs in fields:
            ids=[v['Eq'] for v in vs if 'Eq' in v]
            reg={eq[x] for x in ids if x in eq}
            if len(reg)==1:
                region=reg.pop()
                for x in ids:eq[x]=region
                port[addr['token'],addr['op'],ver]=region
    def resolve(refs):
        regs={port.get(tuple(ref)) for ref in refs}
        return next(iter(regs)) if len(regs)==1 and None not in regs else None
    return resolve

def measure(folder,kind,arm,reference):
    c=Counter(); reject=Counter(); shapes=set(); lengths=Counter(); successes=[]; failures=[]
    for r in rows(folder,kind):
        c['worlds']+=1
        if arm=='scope':
            key=(r['seed'],r['program'],r['round'])
            orig=reference[key] if reference else r
            assert orig['calls']==r['calls'] and orig['new']==r['new'] and orig['picks']==r['picks']
            cert={z['run']:z for z in orig['certs']}
            picks=[(at,cert[at]['options'][key]) for at,(_,key) in orig['bakes']]
            for at,z in picks:lengths[len(z['owners'])]+=1
            byrun={at:z for at,z in picks}
            for at,_ in orig['bakes']:
                if 'rejection' in cert[at]:reject[cert[at]['rejection']]+=1
        else:
            byrun={z['run']:z['scope'] for z in r['certs'] if 'scope' in z}
            for z in r['certs']:
                lengths[len(z['members'])]+=1
                if 'rejection' in z:
                    reject[z['rejection']]+=1
                    if not failures:failures.append(dict(program=r['program'],seed=r['seed'],case=z,choices=r['choices']))
                elif z['stop']=='cancel':reject['cancel']+=1
        c['attempt']+=r['picks'];c['reg']+=len(r['new']);c['decisions']+=r['decisions']
        c['admitted_primitive_including_prefix']+=r['counts']['accepted']
        n=r['native']
        c['layout_steps_accepted_including_prefix']+=n.get('accepted_steps',0)
        c['complete_including_prefix']+=sum(n.get('completed_layouts',{}).values())
        c['expanded_extra_if_complete']+=sum((int(k)-1)*v for k,v in n.get('completed_sizes',{}).items())
        c['bake_decisions']+=sum(a in ('bake','begin','cell','cancel','commit') for a,_ in r['choices'])
        for idx,(layout,run,witness) in enumerate(r['new'],r['prior']):
            scope=byrun[run]; donor=scope['refs']; called=[(q,v) for q,v in r['calls'] if q['graph']['layout']==idx]
            shapes.add(json.dumps([(rules(r['program'])[rule],group,wires) for rule,group,wires in layout]))
            nested=any(q['token'] in scope['owners'] and 'graph' in q for q in r['tape'])
            c['nested_reg']+=nested;c['ever_called']+=bool(called); c['ever_productive']+=any(v>0 for _,v in called)
            c['calls']+=len(called)
            region=region_reader(r) if kind=='panel' else None
            for q,v in called:
                refs=[[p['address']['token'],p['address']['op'],p['version']] for p in q['graph']['boundary']]
                changed=refs!=donor;c['different_binding']+=changed
                c['different_binding_positive']+=changed and v>0
                if region:
                    x,y=region(refs),region(donor)
                    if None not in (x,y):
                        c['region_known']+=1;c['cross_region_attempt']+=x!=y;c['cross_region_positive']+=(x!=y and v>0)
                c['positive']+=v>0;c['nested_positive']+=nested and v>0
            if called and (not successes or (any(v>0 for _,v in called) and not successes[-1]['productive'])):
                successes.append(dict(program=r['program'],seed=r['seed'],scope=scope,registered=[layout,run,witness],tape=r['tape'],choices=r['choices'],pubs=r['pubs'],calls=called,receipt=r['receipts'],layout_feedback=r['layout'],productive=any(v>0 for _,v in called)))
    c['templates']=len(shapes)
    return dict(totals=c,rejections=reject,member_lengths=lengths),dict(calls=successes,failures=failures)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('base',type=Path);a.add_argument('reference',type=Path,nargs='?');args=a.parse_args()
    result={}
    for arm in ('fixed','dynamic','scope'):
        f=args.base/arm
        result[arm]={}
        for kind in ('train','panel'):
            ref={(r['seed'],r['program'],r['round']):r for r in rows(args.reference,kind)} if arm=='scope' and args.reference else {}
            val,examples=measure(f,kind,arm,ref)
            assert val['totals']['worlds']==(16384 if kind=='train' else 2048)
            result[arm][kind]=val
            (args.base/f'{arm}-{kind}-examples.json').write_text(json.dumps(examples))
        rr=[json.loads(p.read_text()) for p in sorted((args.base/arm).glob('round-*.json'))]
        assert len(rr)==16
        for before,after in zip(rr,rr[1:]):assert before['after_rl']['worlds']==after['before']['worlds']
        result[arm]['rounds']=[dict(round=r['round'],seconds=r['seconds'],max_error=r['logp_error'],inference=r['clock']['rl_eval'],**{k:sum(w[k] for w in r['after_rl']['worlds']) for k in ('regions','effective','paid','all_goals')}) for r in rr]
    (args.base/'metrics.json').write_text(json.dumps(result,indent=2))

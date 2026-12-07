"""Matched RLOO on pure monotone constructor panels. No credit for raw graph size."""
import json
import sys
import time
from pathlib import Path

import massive_train as m


def score(row):
    receipt=row['receipt']['credit']
    births,writes,unions,hides=receipt['signed_external']
    # Settled visible births and successful distinct-class unions only.
    # Mutable/hidden rows would require an independent semantic-dedup contract.
    if writes or hides or any(receipt['signed_internal']):
        raise ValueError('outside monotone credit contract')
    admitted=row['reward']['effective']
    if admitted!=births+unions:
        raise ValueError('unattributed operation')
    return admitted


def train(out, mode, checkpoint=None, updates=32):
    from reference_graph import reference,supported
    from functools import lru_cache
    m.storage_check()
    torch=m.torch
    torch.set_num_threads(1)
    out=out/mode
    out.mkdir(parents=True,exist_ok=False)
    net=m.ld.DeltaModel(m.donor()[0]).eval()
    origin=checkpoint or m.CK
    ck=torch.load(origin,weights_only=False)
    net.load_state_dict(ck['model'])
    opt=torch.optim.Adam(net.parameters())
    opt.load_state_dict(ck['adam'])
    for g in opt.param_groups:g['lr']=3e-6
    torch.set_rng_state(ck['rng'])
    training,held=m.pool()
    run=m.api('runs/create',dict(experiment_id='16',run_name='Graph coverage RLOO '+mode,start_time=int(time.time()*1000)))['run']['info']['run_id']
    (out/'run-id').write_text(run)
    graph_mode=mode in ('graph-net','graph-coverage')
    @lru_cache(None)
    def goals(serialized):
        x=json.loads(serialized);program=m.location(x)
        with torch.no_grad(),m.open_world(program,binary=m.LIB) as env:
            teacher=m.episode(net,env,x,m.base_catalog(program),1,0,guide=x['tape'],retain=False,event_mode='unified_query')
        from latent_delta_run import s
        final=teacher['receipt']['final']
        assert s.t.gen.digest(sorted(s.t.gen.digest(v) for v in final))==x['final']
        ref=reference(final)
        return ref-supported(x['x'],ref)
    def covered(x,r):
        wanted=goals(m.ld.canonical(x))
        hits=len(supported(r['receipt']['final'],wanted))
        if hits and not score(r):raise ValueError('coverage without attributed contribution')
        return hits,len(wanted)
    paid=0;start=time.monotonic()
    (out/'protocol.json').write_text(json.dumps(dict(mode=mode,donor=str(origin),planned_updates=updates,
          group=8,batch=32,seed=813700,lr=3e-6,public_paid_cap=16,public_page_cap=4)))
    if updates>32:
        mirror=out/'E';mirror.mkdir()
        (mirror/'run-id').write_text(run)
        (out/'representation.json').write_text(json.dumps(dict(width=128,representation='hash')))
    def log(metrics):
        m.api('runs/log-batch',dict(run_id=run,metrics=[dict(key=k,value=v,step=paid,timestamp=int(time.time()*1000)) for k,v in metrics.items()]))
    def evaluate(step):
        cases=[(x,939010+i*8+j) for i,x in enumerate(held) for j in range(2)]
        results=m.collect(net,cases,'dev')
        metrics=dict(dev_effective=sum(score(r) for r in results),dev_ticks=sum(r['reward']['ticks'] for r in results),
                     dev_cases=len(cases),dev_paid=sum(r['reward']['paid'] for r in results))
        if graph_mode:
            pairs=[covered(x,r) for (x,_),r in zip(cases,results)]
            metrics.update(dev_covered=sum(h for h,g in pairs),dev_known_goals=sum(g for h,g in pairs))
        (out/f'dev-{step}.json').write_text(json.dumps(metrics))
        log(metrics)
    evaluate(0)
    with (out/'curve.jsonl').open('w') as f:
        for i in range(updates):
            tasks=[(training[(4*i+j//8)%len(training)],813700+32*i+j) for j in range(32)]
            rows=m.collect(net,tasks,str(i))
            ticks=torch.tensor([r['reward']['ticks'] for r in rows]).reshape(-1,8)
            eff=torch.tensor([score(r) for r in rows]).reshape(-1,8)
            # Both objectives in ticks; remove costs only for the exploration arm.
            credit=eff
            if graph_mode:
                credit=torch.tensor([covered(x,r)[0] for (x,_),r in zip(tasks,rows)]).reshape(-1,8)
            target=ticks if mode in ('net','graph-net') else 1000*credit
            adv=(target-(target.sum(1,keepdim=True)-target)/7).flatten()
            opt.zero_grad(set_to_none=True);loss_value=0.
            for j in range(0,32,8):
                plans=[m.plan_for(r,m.base_catalog(m.location(x))) for (x,_),r in zip(tasks[j:j+8],rows[j:j+8])]
                lps=m.scores(net,plans)
                error=max((lp.detach()-r['lp']).abs().max().item() for lp,r in zip(lps,rows[j:j+8]))
                if not error<3e-5:
                    snapshot=out/'last-accepted.tmp'
                    torch.save(dict(model=net.state_dict(),adam=opt.state_dict(),rng=torch.get_rng_state(),
                                    next_step=i,donor=str(origin),mode=mode,paid=paid,cells=paid),snapshot)
                    snapshot.replace(out/f'step-{i}.pt')
                    stopped=dict(last_accepted_update=i,last_persisted_update=i,failed_update=i+1,
                                 failed_batch_paid=sum(r['reward']['paid'] for r in rows),failed_batch_trajectories=len(rows),
                                 max_logp_error=error,tolerance=3e-5)
                    (out/'stopped.json').write_text(json.dumps(stopped))
                    m.api('runs/update',dict(run_id=run,status='FAILED',end_time=int(time.time()*1000)))
                    raise ValueError(('policy replay',error))
                loss=-(torch.stack([lp.sum() for lp in lps])*adv[j:j+8]).sum()/32
                loss.backward();loss_value+=loss.item()
            gn=torch.nn.utils.clip_grad_norm_(net.parameters(),1.,error_if_nonfinite=True);opt.step()
            productive=(credit.amax(1)!=credit.amin(1));raw_changes=(eff.amax(1)!=eff.amin(1));changes=(ticks.amax(1)!=ticks.amin(1))
            before=paid;paid+=sum(r['reward']['paid'] for r in rows)
            metrics=dict(step=i+1,traces=(i+1)*32,paid=paid,objective=loss_value,grad=float(gn),ticks=int(ticks.sum()),
                         effective=int(eff.sum()),productive_credit=int(productive.sum()),known_coverage=int(credit.sum()),cost_only=int((~productive&~raw_changes&changes).sum()),
                         other_ops_only=int((~productive&raw_changes).sum()),
                         zero_credit=int((~productive&~raw_changes&~changes).sum()),elapsed=time.monotonic()-start)
            f.write(json.dumps(metrics)+'\n');f.flush();log(metrics)
            mark=i+1 in {8,16,32,128,256,512,1024,updates}
            crossing=before//10000<paid//10000
            if mark or crossing or (updates>32 and (i+1)%64==0):
                tmp=out/'next.pt'
                torch.save(dict(model=net.state_dict(),adam=opt.state_dict(),rng=torch.get_rng_state(),
                                next_step=i+1,donor=str(origin),mode=mode,paid=paid,cells=paid),tmp)
                file=out/f'step-{i+1}.pt'
                tmp.replace(file)
                if crossing and updates>32:
                    import os
                    os.link(file,mirror/f'mark-{paid}.pt')
                if mark:evaluate(i+1)
    m.api('runs/update',dict(run_id=run,status='FINISHED',end_time=int(time.time()*1000)))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('mode',choices=('net','coverage','graph-net','graph-coverage'))
    parser.add_argument('--checkpoint',type=Path)
    parser.add_argument('--updates',type=int,default=32)
    args=parser.parse_args()
    train(args.out,args.mode,args.checkpoint,args.updates)

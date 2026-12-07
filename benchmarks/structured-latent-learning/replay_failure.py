"""Reconstruct the last accepted state in isolation and measure the rejected batch. Never update it."""
import json
from pathlib import Path
import sys
import massive_train as m
from latent_delta_compile import score


def diagnose(folder):
    evidence=json.loads((folder/'stopped.json').read_text())
    last=evidence['last_persisted_update'];failed=evidence['failed_update']
    torch=m.torch;torch.set_num_threads(1)
    ck=torch.load(folder/f'step-{last}.pt',weights_only=False)
    net=m.ld.DeltaModel(m.donor()[0]).eval();net.load_state_dict(ck['model'])
    opt=torch.optim.Adam(net.parameters());opt.load_state_dict(ck['adam']);torch.set_rng_state(ck['rng'])
    ledger=[json.loads(s) for s in (folder/'curve.jsonl').read_text().splitlines()]
    data,_=m.pool();history=[]
    mode=json.loads((folder/'protocol.json').read_text())['mode']
    from reference_graph import reference,supported
    known={}
    def get_coverage(x,r):
        key=m.ld.canonical([str(m.location(x)),x['x']])
        if key not in known:
            p=m.location(x)
            with torch.no_grad(),m.open_world(p,binary=m.LIB) as env:
                ref=m.episode(net,env,x,m.base_catalog(p),1,0,guide=x['tape'],retain=False,event_mode='unified_query')
            terms=reference(ref['receipt']['final'])
            known[key]=terms-supported(x['x'],terms)
        return len(supported(r['receipt']['final'],known[key]))
    for i in range(last,failed):
        tasks=[(data[(4*i+j//8)%len(data)],813700+32*i+j) for j in range(32)]
        rows=m.collect(net,tasks,'diagnostic')
        ticks=torch.tensor([r['reward']['ticks'] for r in rows]).reshape(-1,8)
        target=ticks if mode=='graph-net' else 1000*torch.tensor([get_coverage(x,r) for (x,_),r in zip(tasks,rows)]).reshape(-1,8)
        adv=(target-(target.sum(1,keepdim=True)-target)/7).flatten()
        if i<failed-1:assert ticks.sum().item()==ledger[i]['ticks']
        opt.zero_grad(set_to_none=True);errors=[]
        for j in range(0,32,8):
            plans=[m.plan_for(r,m.base_catalog(m.location(x))) for (x,_),r in zip(tasks[j:j+8],rows[j:j+8])]
            lp=m.scores(net,plans)
            for y,(l,r,plan) in enumerate(zip(lp,rows[j:j+8],plans)):
                dist=(l.detach()-r['lp']).abs();err=dist.max().item()
                if err>=3e-5:
                    pos=int(dist.argmax());x,seed=tasks[j+y];p=m.location(x);cat=m.base_catalog(p)
                    with torch.no_grad(),m.open_world(p,binary=m.LIB) as env:
                        serial=m.episode(net,env,x,cat,1,seed,choices=r['choices'],retain=False,record_page=True,event_mode='unified_query')
                    with torch.no_grad():single=score(net,plan,1,'unified_query')
                    errors.append(dict(index=j+y,pos=pos,kind=r['choices'][pos][0],seed=seed,max_error=err,
                        rollout_logp=float(r['lp'][pos]),replay_logp=l[pos].detach().item(),unbatched_logp=float(serial['lp'][pos]),
                        single_plan_logp=single[pos].item(),same_native_receipt=serial['receipt']['credit']==r['receipt']['credit'],
                        same_tape=serial['tape']==r['tape']))
            if i<failed-1:
                loss=-(torch.stack([l.sum() for l in lp])*adv[j:j+8]).sum()/32
                loss.backward()
        if i<failed-1:
            assert not errors
            norm=float(torch.nn.utils.clip_grad_norm_(net.parameters(),1.,error_if_nonfinite=True))
            assert abs(norm-ledger[i]['grad'])<1e-4
            opt.step()
        else:
            history=dict(reconstructed_updates=failed-1-last,failed_update=failed,errors=errors,
                         failed_batch_paid=sum(r['reward']['paid'] for r in rows),failed_batch_traces=len(rows))
            assert errors
    (folder/'replay-diagnosis.json').write_text(json.dumps(history,indent=2))


if __name__=='__main__':diagnose(Path(sys.argv[1]))

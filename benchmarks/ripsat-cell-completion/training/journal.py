"""Tensorize public Native decisions; no target-dependent candidate filtering."""
import math
from collections import defaultdict
import torch
from torch.nn import functional as F
from torch.nn.utils.rnn import pad_sequence as pad
from cem_v11.latent_delta import address, canonical, features


def compile_row(row):
    decisions=defaultdict(list)
    for d in row['public_decisions']:
        decisions[d['event_count']].append(d)
    scopes={s['run']:s['options'] for s in row['certificates']}
    pointer={s['run']:{tuple(label):(role,tag) for label,role,tag in s.get('pointer',())} for s in row['certificates']}
    records=[]; live={}; blocks=[]; events=[]; ops=[]; selections=[]
    bake_defs=[]
    ports={};fields={}
    def register(identity,text):
        live[identity]=3+len(records)
        records.append(text)
    for ix,ev in enumerate(row['pubs']):
        old=live.copy()
        edits={}
        for rec in ev:
            kind=rec[0]
            if kind=='run': run=rec[1]
            if kind=='updates':
                a,r=rec[2]; k=address(a); ports[k]=r; edits[k]=True
            if kind=='observed_fields':
                a,v,f=rec[2]; k=address(a); fields[k]=(v,f); edits[k]=True
            if kind=='retired':
                k=address(rec[2]);ports.pop(k,None);fields.pop(k,None);live.pop(('port',k),None)
        for k in edits:
            if k in ports:
                f=fields.get(k); register(('port',k),canonical(('port',k,ports[k],f if f and f[0]==ports[k]['version'] else None)))
        for rec in ev:
            if rec[0]=='recipe': register(('recipe',rec[1]),rec[2])
        payload=[]
        for rec in ev:
            kind=rec[0]; a=b=None; tag=rec
            if kind in ('updates','observed_fields','retired','recipe'):
                k=('recipe',rec[1]) if kind=='recipe' else ('port',address(rec[2] if kind=='retired' else rec[2][0]))
                a,b=old.get(k),live.get(k);tag=(kind,rec[1],k,a is not None,b is not None)
            payload.append((canonical(tag),a,b))
        events.append(payload)
        blocks.append((len(ops),list(live.values())))
        ops.append(('event',ix,None))
        pending=2
        for d in decisions[ix+1]:
            def source(action):
                kind,k=action
                if kind in ('submit','end'):return int(kind=='submit')
                if kind=='port':return live['port',tuple(k[:2])]
                if kind=='recipe':return live[kind,k]
                if (kind,k) in d.get('member_tags',{}):
                    role,tag=d['member_tags'][kind,k]
                    bake_defs.append(([2 if role is None else live['recipe',role]],tag))
                    return -len(bake_defs)
                if (kind,k) in pointer.get(run,{}):
                    role,tag=pointer[run][kind,k]
                    bake_defs.append(([2 if role is None else live['recipe',role]],tag))
                    return -len(bake_defs)
                layout=scopes[run][k]['layout']
                bake_defs.append(([live['recipe',rid] for rid,_,_ in layout],canonical(layout)))
                return -len(bake_defs)
            domain=[source(a) for a in d['domain']]
            j=d['domain'].index(d['chosen'])
            selections.append((len(ops),domain,j))
            ops.append(('input',pending,canonical(('budget',16,16-d['paid'],4,d['remaining_page']))))
            pending=domain[j]
        if decisions[ix+1]:
            ops.append(('input',pending,None))
            if ix+1<len(row['pubs']) and row['pubs'][ix+1][0][0]=='resources':
                ops.append(('input',2,None))
    return (records,events,blocks,ops,selections,bake_defs)


def batch_loss(net,plans,weights,temp,device):
    width=net.controls.embedding_dim
    names=list(dict.fromkeys(t for p in plans for t in p[0]))
    lookup={t:i+3 for i,t in enumerate(names)}
    # Record encoder uses a padding mask; bucket lengths to limit padded attention.
    from cem_v11.structured_records import token_rows
    groups=defaultdict(list)
    for i,t in enumerate(names):groups[len(token_rows(t)).bit_length()].append(i)
    chunks=[];indices=[]
    for group in groups.values():
        chunks.append(net.records([names[i] for i in group]));indices.extend(group)
    rec=torch.cat([net.controls.weight[:3],torch.cat(chunks)[torch.tensor(indices).argsort().to(device)]])
    def feat(tag):return F.pad(features(tag),(0,width-128))
    remaps=[]; specials=[]
    for names_,_,_,_,_,bakes in plans:
        mapping={i:i for i in range(3)}
        mapping.update({i+3:lookup[t] for i,t in enumerate(names_)})
        for i,(roles,text) in enumerate(bakes):
            mapping[-1-i]=len(rec)+len(specials)
            specials.append(rec[[mapping[j] for j in roles]].mean(0)+feat(text).to(device))
        remaps.append(mapping)
    rows=torch.cat([rec,torch.stack(specials)]) if specials else rec
    nevents=sum(len(p[1]) for p in plans)
    value=F.pad(rows,(0,0,1,0)); tags=[];old=[];new=[];seq=[]; meters=[];ks=[];positions=[];domains=[];targets=[];ws=[]
    length=max(len(p[3]) for p in plans);offset=0
    for b,((_,events,blocks,ops,sels,_),m) in enumerate(zip(plans,remaps)):
        for ev in events:
            tags.append(torch.stack([feat(t) for t,_,_ in ev]))
            old.append(torch.tensor([1+m[a] if a is not None else 0 for _,a,_ in ev]))
            new.append(torch.tensor([1+m[c] if c is not None else 0 for _,_,c in ev]))
        blocks=dict(blocks);ids=[];budget=[];visible=[]
        for i,(kind,j,meter) in enumerate(ops):
            if i in blocks:
                mask=torch.zeros(len(rows),dtype=torch.bool);mask[[m[k] for k in blocks[i]]]=True
            visible.append(mask);ids.append(len(rows)+offset+j if kind=='event' else m[j])
            budget.append(feat(meter) if meter else torch.zeros(width))
        seq.append(torch.tensor(ids));meters.append(torch.stack(budget));ks.append(torch.stack(visible+[mask]*(length-len(ids))))
        for i,((pos,domain,j),w) in enumerate(zip(sels,weights[b],strict=True)):
            positions.append(b*length+pos);domains.append(torch.tensor([m[k] for k in domain]));targets.append(j);ws.append(w)
        offset+=len(events)
    def pack(xs,fill=0):return pad(xs,batch_first=True,padding_value=fill).to(device)
    lengths=torch.tensor([len(v) for v in tags])
    delta=pack(tags)-value[pack(old)]+value[pack(new)]
    padding=(torch.arange(delta.shape[1])[None]>=lengths[:,None]).to(device)
    q=(net.controls.weight[2]+feat('event slot 0').to(device)).expand(nevents,1,-1)
    enc=net.encoder
    ev=enc.norm1(q+enc.self_attn(q,delta,delta,key_padding_mask=padding,need_weights=False)[0])
    ev=enc.norm2(ev+enc.linear2(enc.activation(enc.linear1(ev))))[:,0]
    angle=torch.arange(length,device=device)[:,None]*net.record_tokens.freq
    x=torch.cat((rows,ev))[pack(seq)]+pack(meters)+torch.stack((angle.sin(),angle.cos()),-1).flatten(1)
    blk=net.block
    causal=torch.ones((length,length),device=device,dtype=torch.bool).triu(1)
    h=blk.norm1(x+blk.self_attn(x,x,x,attn_mask=causal,need_weights=False)[0])
    a=blk.multihead_attn;heads=a.num_heads
    q=F.linear(h,a.in_proj_weight[:width],a.in_proj_bias[:width]).reshape(len(plans),length,heads,-1).transpose(1,2)
    k,v=[t.reshape(-1,heads,width//heads).transpose(0,1)[None].expand(len(plans),-1,-1,-1) for t in net.project_context(rows).chunk(2,-1)]
    z=F.scaled_dot_product_attention(q,k,v,attn_mask=torch.stack(ks).to(device)[:,None])
    h=blk.norm2(h+a.out_proj(z.transpose(1,2).reshape_as(h)))
    query=net.read(blk.norm3(h+blk.linear2(blk.activation(blk.linear1(h))))).reshape(-1,width)[positions]
    domain=pack(domains,-1)
    logits=(net.key(rows)[domain.clamp_min(0)]*query[:,None]).sum(-1)/(math.sqrt(width)*temp)
    lp=logits.masked_fill(domain<0,-torch.inf).log_softmax(-1).gather(1,torch.tensor(targets,device=device)[:,None]).flatten()
    return -(lp*torch.tensor(ws,device=device)).sum(),lp

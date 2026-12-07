"""Check shared encoder order sensitivity and differentiable duplicate reuse in an independent clone."""
import copy
import json
import sys
from pathlib import Path
from types import MethodType
import latent_foundation_train as f

sys.path.insert(0,str(Path(__file__).parent))
from structured_rows import ordered_records,chunk_features


def test(out):
    torch=f.torch;torch.set_num_threads(1)
    ck=torch.load(out/'ordered/E/mark-32777.pt',weights_only=False)
    a=f.init('E');a.load_state_dict(ck['model'])
    b=copy.deepcopy(a);a.records=MethodType(ordered_records,a);b.records=MethodType(ordered_records,b)
    shard=json.loads((f.OUT/'manifest.json').read_bytes())['shards'][0][0]
    r=next(r for r in f.rows(shard) if 'plan' in r)
    raw=next(t for t in r['plan']['records'] if not t.startswith('["port"'))
    item=json.loads(raw);item[0][0],item[0][1]=item[0][1],item[0][0]
    reverse=f.ld.canonical(item)
    assert not torch.equal(chunk_features(raw),chunk_features(reverse))
    batched=a.records([raw,reverse,raw])
    serial=torch.cat([b.records([text]) for text in (raw,reverse,raw)])
    weights=torch.linspace(.3,1.1,batched.numel()).reshape_as(batched)
    (batched*weights).sum().backward();(serial*weights).sum().backward()
    val=float((batched-serial).detach().abs().max())
    err=max((p.grad-q.grad).abs().max().item() for p,q in zip(a.encoder.parameters(),b.encoder.parameters()))
    assert torch.allclose(batched,serial,atol=2e-5,rtol=1e-5)
    for p,q in zip(a.encoder.parameters(),b.encoder.parameters()):
        torch.testing.assert_close(p.grad,q.grad,atol=4e-5,rtol=6e-5)
    (out/'ordered-cache-check.json').write_text(json.dumps(dict(forward_max=val,gradient_max=err,
            permutation_vector_l2=float((batched[0]-batched[1]).detach().norm()),structured_parameters=sum(p.numel() for p in a.parameters()))))


if __name__=='__main__':test(Path(sys.argv[1]))

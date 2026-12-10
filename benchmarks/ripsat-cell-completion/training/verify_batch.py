"""Check suffix logits and gradients against the complete Native CE replay."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from round_train import *
device = sys.argv[1] if len(sys.argv) > 1 else DEVICE
cpu=model(416,SEED)
entries=corpus(cpu)
learner=copy.deepcopy(cpu).to(device)
subset=random.Random(SEED).sample(entries,8)
expected=[]
weights=[]
counts=sum(len(e[1]) for e in subset)
for job,suffix,plan,cut in subset:
    row=world(cpu,job,suffix,grad=True)
    expected.append(row['lp'].detach())
    (-row['lp'][cut:].sum()/counts).backward()
    weights.append([1/counts if i>=cut else 0. for i in range(len(row['lp']))])
loss,lp=batch_loss(learner,[e[2] for e in subset],weights,1.,device)
loss.backward()
ref=torch.cat(expected)
err=float((ref-lp.detach().cpu()).abs().max())
torch.testing.assert_close(lp.detach().cpu(),ref,atol=2e-5,rtol=1e-5)
v=torch.cat([p.grad.flatten() for p in cpu.parameters() if p.grad is not None])
u=torch.cat([p.grad.flatten().cpu() for p in learner.parameters() if p.grad is not None])
rel=float((v-u).norm()/v.norm())
assert rel<1e-4,rel
print(json.dumps(dict(max_logp=err,relative_grad_l2=rel,actions=counts,device=device)))

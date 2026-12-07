"""Repeated independent normal starts with a common elapsed-time cap; one warm-up is excluded."""
import json
from pathlib import Path
import random
import time
import torch


def run(f,checkpoint,budget=10):
    import latent_foundation_eval as e
    net=f.init('E')
    ck=torch.load(checkpoint,weights_only=False);net.load_state_dict(ck['model']);torch.set_num_threads(1)
    cases=e.panel('dev')
    def once(x,seed):
        program=e.location(x);cat=e.base_catalog(program)
        with e.receiver(program,binary=e.c.s.n.BIN) as env:
            return e.episode(net,env,x,cat,1,seed,event_mode='unified_query',retain=False)
    trials=[]
    with torch.no_grad():
        once(cases[0],892009)
        for trial in range(3):
            order=list(range(len(cases)));random.Random(85070+trial).shuffle(order)
            start=time.monotonic();rows=[];i=0
            while time.monotonic()-start<budget:
                x=cases[order[i%len(order)]];seed=683710+trial*10000+i
                r=once(x,seed);end=time.monotonic()-start
                rows.append(dict(case=order[i%len(order)],seed=seed,finish=end,in_budget=end<=budget,**r['reward']))
                i+=1
            trials.append(dict(budget_s=budget,wall_s=end,episodes=rows))
    (checkpoint.parent/f'wall-budget-{ck["cells"]}.json').write_text(json.dumps(trials))

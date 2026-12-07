"""Estimate conditional future returns on training states, including unsuccessful continuations."""
import gzip
import itertools
import json
import statistics
import sys
from pathlib import Path

import massive_train as m


def abi(actions):
    return [(kind,tuple(v) if isinstance(v,list) else v) for kind,v in actions]


def estimate(root):
    m.storage_check();m.torch.set_num_threads(1)
    net=m.ld.DeltaModel(m.donor()[0]).eval()
    net.load_state_dict(m.torch.load(m.CK,weights_only=False)['model'])
    rows=list(map(json.loads,gzip.open(root/'multi-training.jsonl.gz','rt')))
    with gzip.open(root/'conditional-value-samples.jsonl.gz','wt') as samples,gzip.open(root/'conditional-multi.jsonl.gz','wt') as data:
        for i,row in enumerate(rows):
            p=m.location(row['x']);cat=m.base_catalog(p)
            engine=m.v3.FrozenEngine(net,'conditional-value',m.ld.features,16,cooperative=True)
            def one(spec):
                target,j=spec
                prefix=abi(row['prefix']+[row['choices'][str(target)]])
                with m.open_world(p,binary=m.LIB) as env:
                    result=m.episode(net,env,row['x'],cat,1,967000+i*197+j,choices=itertools.chain(prefix,itertools.repeat(None)),
                                     version='conditional-value',retain=False,event_mode='unified_query',engine=engine)
                assert result['choices'][:len(prefix)]==prefix
                return dict(target=target,seed=967000+i*197+j,**result['reward'])
            tasks=[(t,j) for t in row['targets'] for j in range(8)]
            try:
                with m.torch.no_grad():observations=m.v3.cooperative_map(engine,one,tasks,len(tasks))
            finally:engine.close()
            row['returns']={str(t):statistics.mean(o['ticks'] for o in observations if o['target']==t) for t in row['targets']}
            data.write(json.dumps(row)+'\n')
            samples.write(json.dumps(dict(state=row['state'],outcomes=observations))+'\n')


if __name__=='__main__':estimate(Path(sys.argv[1]))

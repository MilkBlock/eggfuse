"""Mirror native receipts to the local MLflow server, replay-safe by run/key/step."""
from pathlib import Path
import gzip
import hashlib
import json
import sys
from mlflow import MlflowClient
from mlflow.entities import Metric

base=Path(sys.argv[1])
client=MlflowClient(tracking_uri='sqlite:///'+str(Path.home()/'Library/Application Support/CEMResearch/round-tracking/rounds.db'))
name='EggFuse Apply Composition Dec11 verified suffix'
exp=client.get_experiment_by_name(name)
eid=exp.experiment_id if exp else client.create_experiment(name)
for folder in sorted(base.glob('w*-*')):
    if not (folder/'learning.json').exists():continue
    tag=folder/'mlflow-verified-id.txt'
    if not tag.exists():
        tag.write_text(client.create_run(eid,run_name=folder.name).info.run_id)
    rid=tag.read_text().strip()
    learning=json.loads((folder/'learning.json').read_bytes())
    params=dict(arm=folder.name,seed=71,device='CPU',brothers=8,
                checkpoint=hashlib.sha256((folder/'working-16.pt').read_bytes()).hexdigest())
    metrics={}
    for path in sorted(folder.glob('round-*.json')):
        row=json.loads(path.read_bytes())
        params['parameters']=row['params']
        step=row['round']
        for key in ('seconds','training_ticks','training_effective','logp_error','ce_actions','rl_worlds','rl_updates'):
            metrics[key,step]=row[key]
        for k,v in learning['rounds'][str(step)].items():
            metrics['train_'+k,step]=v
        for phase in ('before','after_ce','after_rl'):
            for k in ('regions','paid','effective','all_goals','coverage90'):
                metrics[phase+'_'+k,step]=sum(w[k] for w in row[phase]['worlds'])
    for path in folder.glob('*-16*.json.gz'):
        data=json.load(gzip.open(path))
        for k in ('regions','paid','effective','all_goals'):
            metrics[path.name.split('.')[0]+'_'+k,16]=sum(w[k] for w in data['worlds'])
    for k,v in params.items():client.log_param(rid,k,v)
    existing=client.get_run(rid).data.metrics
    batch=[]
    for k in {k for k,s in metrics}:
        prior={m.step:m.value for m in client.get_metric_history(rid,k)} if k in existing else {}
        for (key,step),v in metrics.items():
            if key!=k:continue
            if step in prior:
                assert v==prior[step]
            else:
                ts=int((folder/f'round-{step:02d}.json').stat().st_mtime*1000)
                batch.append(Metric(k,v,ts,step))
    if batch:client.log_batch(rid,metrics=batch)
    client.set_terminated(rid)
    assert len(client.get_metric_history(rid,'rl_worlds'))==16
    print(folder.name,rid,len(metrics),flush=True)

# Export only verified studies. Earlier draft counters included replayed prefix costs.
import sqlite3
ids=[p.read_text().strip() for p in base.glob('w*-*/mlflow-verified-id.txt')]
db=Path.home()/'Library/Application Support/CEMResearch/round-tracking/rounds.db'
with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as con,gzip.open(base/'verified-mlflow.json.gz','wt') as out:
    con.row_factory=sqlite3.Row
    con.execute('BEGIN')
    payload={'experiment':name,'id':eid}
    for table in ('runs','params','tags','metrics'):
        query='select * from '+table+' where run_uuid in ('+','.join('?' for _ in ids)+')'
        payload[table]=[dict(row) for row in con.execute(query,ids)]
    assert len(payload['runs'])==len(ids)
    json.dump(payload,out)
    print(eid,len(ids),len(payload['metrics']))

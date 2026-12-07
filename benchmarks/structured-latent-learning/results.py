"""Produce compact audit tables from the measured journals, including incomplete branches."""
import json
from collections import Counter
from pathlib import Path
import sys
import urllib.request


def read(path):
    return json.loads(path.read_bytes())


def traces(path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.endswith('}')]


def summarize(root):
    result={'foundation':{},'small_experiments':{}}
    rows=['# Structured Latent Learning & Graph Coverage','',
          '学习曲线、各运行的 MLflow 与原始账本见 [RUNS.md](RUNS.md)。下列 Native 指标均从正常初态采样。','',
          '|输入及宽度|Cell|优化器更新|监督动作|累计学习秒|独立开发 CE|有效操作|已覆盖目标/参考目标|完成正任务|跨 Run 消费|净 ticks|',
          '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for label,sub in [('Hash128',''),('Ordered128','ordered'),('Hash256','hash256'),('Ordered256','ordered256')]:
        folder=root/sub/'E';journal=traces(folder/'curve.jsonl');by_cells={r['cells']:r for r in journal}
        current=journal[-1]
        marks={};base=Path('/Volumes/EggFuseWorkspace/latent-delta-foundation-v1/E')
        for p in sorted(folder.glob('coverage-dev-*.json'),key=lambda p:int(p.stem.split('-')[-1])):
            n=int(p.stem.split('-')[-1]);dev=folder/f'dev-{n}.json'
            if not dev.exists() and not sub:dev=base/f'dev-{n}.json'
            if not dev.exists():continue
            d=read(dev);g=read(p);j=by_cells[n]
            info=dict(dev=d,covered=sum(r['covered'] for r in g),goals=sum(r['goals'] for r in g),wall=sum(r['inference_wall'] for r in g),
                      **{k:j[k] for k in ['elapsed','step','actions','rss_bytes','cells']})
            marks[n]=info
            rows.append(f"|{label}|{n:,}|{j['step']:,}|{j['actions']:,}|{j['elapsed']:.1f}|{d['validation_ce']:.3f}|{d['effective']}|{info['covered']}/{info['goals']}|{d['complete_positive']}/{d['positive']}|{d['productive_internal_consumers']}|{d['ticks']}|")
        p=folder/'sampled-flops.json';samples=read(p) if p.exists() else []
        rate=sum(r['flops'] for r in samples)/sum(r['cells'] for r in samples)/1e9 if samples else None
        final={}
        for p in folder.glob('coverage-final-*.json'):
            g=read(p);f=folder/p.name.replace('coverage-','')
            final=dict(covered=sum(r['covered'] for r in g),goals=sum(r['goals'] for r in g),cases=len(g),
                       native=read(f) if f.exists() else None)
        wall={}
        for p in folder.glob('wall-budget-*.json'):
            trials=read(p);v=[r for t in trials for r in t['episodes'] if r['in_budget']]
            wall=dict(trials=len(trials),seconds=sum(t['budget_s'] for t in trials),completed=len(v),
                      paid=sum(r['paid'] for r in v),effective=sum(r['effective'] for r in v),ticks=sum(r['ticks'] for r in v))
        result['foundation'][label]=dict(current=current,development=marks,independent_final=final,
                                measured_time_budget=wall,estimated_training_GFLOPs_per_Cell=rate)
    rows+=['','## 目标与奖励对照','',
           '|学习目标|更新|训练曝光|开发有效操作|开发净 ticks|','|---|---:|---:|---:|---:|']
    for name in ['multi-single','multi-set','multi-weighted','multi-conditional','graph-net','graph-coverage','net','coverage']:
        folder=root/name;curve=traces(folder/'curve.jsonl');epoch=curve[-1];d=read(folder/f'dev-{epoch["step"]}.json')
        rid=(folder/'run-id').read_text().strip()
        url='http://localhost:6100/api/2.0/mlflow/runs/get?run_id='+rid
        run=json.load(urllib.request.urlopen(url,timeout=5))['run']
        if not run['data']['metrics']:raise ValueError('no visible metrics')
        result['small_experiments'][name]=dict(end=epoch,initial=read(folder/'dev-0.json'),dev=d,run_id=rid,
             groups={k:sum(r.get(k,0) for r in curve) for k in ('productive_credit','cost_only','other_ops_only','zero_credit')})
        exposure=str(epoch['cells'])+' Cell' if 'cells' in epoch else str(epoch['traces'])+' 条轨迹'
        rows.append(f"|{name}|{epoch['step']}|{exposure}|{d['dev_effective']}|{d['dev_ticks']}|")
    rows+=['','## 独立终验与等推理墙钟','',
          '|模型|终验有效操作|正任务完成|正确空停止|目标覆盖|同墙钟有效操作/秒|','|---|---:|---:|---:|---:|---:|']
    for k,a in result['foundation'].items():
        g=a['independent_final'];v=g.get('native');w=a['measured_time_budget']
        if v:
            eps=f"{w['effective']/w['seconds']:.2f}" if w else '待测'
            rows.append(f"|{k}|{v['effective']}|{v['complete_positive']}/{v['positive']}|{v['empty_stop']}/{v['cases']-v['positive']}|{g['covered']}/{g['goals']}|{eps}|")
    rows+=['','覆盖分母为独立 Native 饱和参考图中的公开、可由常量锚定、初态尚无的构造项。等式在评估图中以共享 e-class 匹配。未锚定的循环及其他未计量知识不能据此判为遗漏。终图与任务完成另按原独立判据计。单训练随机流。正式权重晋升未执行。']
    (root/'results.json').write_text(json.dumps(result,indent=2))
    (root/'RESULTS.md').write_text('\n'.join(rows)+'\n')


if __name__=='__main__':summarize(Path(sys.argv[1]))

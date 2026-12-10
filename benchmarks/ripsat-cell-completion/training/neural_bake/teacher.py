import os
import json
from pathlib import Path
from collections import Counter
import round_train as train


def corpus(net):
    protocol=os.environ['CEM_BAKE_MEMBERS']
    os.environ['CEM_BAKE_MEMBERS']='scope'
    credit=os.environ.pop('CEM_ROOT_CREDIT',None)
    try:
        original=train.corpus(net)
    finally:
        if credit is not None:os.environ['CEM_ROOT_CREDIT']=credit
        os.environ['CEM_BAKE_MEMBERS']=protocol
    result=[]
    counts=Counter()
    for job,suffix,_,cut in original:
        os.environ['CEM_BAKE_MEMBERS']='scope'
        try:
            previous=train.world(net,job,suffix)
        finally:
            os.environ['CEM_BAKE_MEMBERS']=protocol
        choices=[]
        for d in previous['public_decisions'][cut:]:
            if any(k=='bake' for k,_ in d['domain']):
                assert d['chosen'][0]=='submit'
                counts['old_skip']+=1
            else:choices.append(d['chosen'])
        actions=iter(choices)
        def teacher(labels,*_):
            if any(k=='begin' for k,_ in labels):
                counts['new_skip']+=1
                return ('submit',0)
            return next(actions)
        row=train.world(net,job,teacher)
        assert next(actions,None) is None
        for field in ('tape','registrations'):assert row[field]==previous[field],field
        for field in ('credit','final','counts'):assert row['receipt'][field]==previous['receipt'][field],field
        assert cut==row['suffix_offset']
        result.append((job,row['choices'][cut:],train.compile_row(row),cut))
    (Path(os.environ['CEM_ARM_RESULTS'])/(protocol+'-teachers.json')).write_text(json.dumps(dict(counts,examples=len(result))))
    return result


def verified_higher_entries(net):
    folder = Path(os.environ["CEM_HIGHER_TEACHER_DIR"])
    admitted = {r["seed"]: r for r in json.loads((folder/"teacher-pairs.json").read_bytes()) if r["admitted"]}
    entries = []
    for case in json.loads((folder/"three-independent-witnesses.json").read_bytes()):
        if case["world"] not in admitted:
            continue
        job = train.WorldRequest(Path(case["program"]),case["initial"],case["world"],bake=True,trace_public=True)
        choices = [(kind,tuple(ref) if isinstance(ref,list) else ref) for kind,ref in case["actions"]]
        row = train.world(net,job,choices)
        assert row["receipt"]["credit"] == case["receipt"]["credit"]
        assert row["reward"] == admitted[case["world"]]["higher_reward"]
        assert row["tape"] == case["tape"]
        entries.append((job, choices, train.compile_row(row), 0))
    if not entries:
        raise ValueError("no verified cost-saving Higher demonstrations")
    return entries


def verified_asd_entries(net, archive, rollout_entries):
    from dataclasses import replace
    import gzip
    entries = []
    with gzip.open(archive, "rt") as stream:
        records = json.load(stream)
    for record in records:
        source = rollout_entries[record["index"]][0]
        job = replace(source, seed=record["seed"], behavior_temperature=2.,
                      prefix=source.prefix if record["restored"] else None)
        choices = train.actions(record["choices"])
        row = train.world(net, job, choices)
        assert row["receipt"]["credit"] == record["credit"]
        assert row["reward"] == record["reward"]
        assert train.key(train.graph(row["receipt"]["final"])) == record["final_hash"]
        entries.append((job, choices, train.compile_row(row), row["suffix_offset"]))
    return entries

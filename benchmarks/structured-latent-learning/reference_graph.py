"""Offline coverage of anchored, visible reference constructor terms on a typed graph."""
from functools import lru_cache


def index(rows):
    by_table={}
    for r in rows:
        v=r['values']
        if r['subsumed'] or not v or 'eq' not in v[-1]:continue
        args=tuple(('class',a['sort'],a['eq']) if 'eq' in a else ('value',a['sort'],a['value']) for a in v[:-1])
        by_table.setdefault((r['table'],v[-1]['sort']),[]).append((args,(v[-1]['sort'],v[-1]['eq'])))
    return by_table


def reference(rows):
    tables=index(rows);known={};terms=set()
    for _ in range(1+sum(map(len,tables.values()))):
        possible={}
        for head,entries in tables.items():
            for args,out in entries:
                if all(a[0]=='value' or a[1:] in known for a in args):
                    term=(head,tuple(a if a[0]=='value' else known[a[1:]] for a in args))
                    if out not in known:possible.setdefault(out,[]).append(term)
        if not possible:break
        known.update({out:min(ts,key=repr) for out,ts in possible.items()})
    for head,entries in tables.items():
        for args,out in entries:
            if all(a[0]=='value' or a[1:] in known for a in args):
                terms.add((head,tuple(a if a[0]=='value' else known[a[1:]] for a in args)))
    return terms


def supported(rows,terms):
    tables=index(rows)
    @lru_cache(None)
    def match(term):
        head,children=term;result=set()
        for args,out in tables.get(head,[]):
            if len(args)!=len(children):continue
            if all((a==c if a[0]=='value' else c[0]!='value' and a[1:] in match(c))
                   for a,c in zip(args,children)):
                result.add(out)
        return result
    return {t for t in terms if match(t)}

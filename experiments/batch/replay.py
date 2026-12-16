"""Recheck decisions independently. Timing samples are evidence, not replay constants."""
from collections import Counter,defaultdict
from si.bridge import HERE,read_json,sha,root
from wave_inversion import check
from experiments.revalue.check import validator
from .runner import OUT,OLD,PLAN,inputs,batch,planner,measure,full,delta


def aggregate(rows):
    totals = {}
    for label in ("full","batch","delta"):
        calls = Counter()
        for row in rows:
            calls.update(row["metrics"][label]["calls"])
        totals[label] = dict(entries=dict(calls),calls=sum(calls.values()),
                             fuel=sum(r["metrics"][label]["fuel"] for r in rows))
        if label!="delta":
            totals[label]["ns"] = [sum(r["ns"][label][i] for r in rows) for i in range(len(PLAN["orders"]))]
    pairs = list(zip(totals["full"]["ns"],totals["batch"]["ns"]))
    return dict(states=len(rows),expanded=sum(r["result"][2]["expanded"] for r in rows),
                faster=all(b<a for a,b in pairs),**totals)


def audit():
    rows = read_json(OUT/"measurements.json")
    saved,resumed = [read_json(OUT/(k+".json")) for k in ("saved","resumed")]
    groups = defaultdict(list)
    validators = {}
    expected = set()
    seen = set()
    session = planner(batch)
    for row,(name,args) in zip(rows,inputs(),strict=True):
        lines,pool,cur,free,left = args
        if name not in validators:
            validators[name] = validator(lines)
        verify = validators[name]
        result,cost,_,initial = measure(batch,session,args)
        a,v,stats = result
        key = initial["contextRoot"]
        check(key not in seen and name==row["name"] and len(initial["actions"])==row["actions"],"State drift")
        seen.add(key)
        check(result==row["result"] and cost==row["metrics"]["batch"],"Batch drift")
        verify(tuple(pool),cur,left,"live48",a,v,stats)
        for ns in row["ns"].values():
            check(len(ns)==len(PLAN["orders"]) and all(type(t) is int and t>0 for t in ns),"Invalid timer")
        n = stats["expanded"]
        if n>8:
            expected.add(key)
            snap = batch.advance(session,initial,8,key)
            check(snap==saved[key],"Checkpoint drift")
            verify(tuple(pool),cur,left,"live8",*batch.summarize(snap))
            check(batch.advance(session,initial,48,key)==resumed[key],"Resume drift")
        groups["small" if row["actions"]<=4 else "large"].append(row)
        groups["zero" if not n else "short" if n<=8 else "deep"].append(row)
        groups["new" if name in PLAN["scenarios"] else "old"].append(row)
    check(expected==set(saved)==set(resumed) and expected,"Resume coverage")
    paths = [OLD/"calls.json",batch.BATCH,batch.LIVE,batch.RULE,batch.SOURCE,batch.DEPTH,
             batch.ANCESTOR,batch.OLD,batch.REL,batch.FILTER,delta.DELTA,
             *sorted((HERE/"experiments/batch").glob("*.py")),
             *[HERE/"experiments"/file for file in ("incremental/selector.py","revalue/selector.py",
               "revalue/check.py","horizon/replay.py","horizon/selector.py","incremental/seal.py")],
             *[OUT/(k+".json") for k in ("seal","measurements","saved","resumed")]]
    return dict(status="PASS_BOUNDED",total=aggregate(rows),groups={k:aggregate(v) for k,v in groups.items()},
                resumed=len(expected),digest=root("a13-bundle",saved),
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in paths})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A13 archive changed")
    print("PASS_BOUNDED A13")

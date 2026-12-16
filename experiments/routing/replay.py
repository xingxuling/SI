"""Independent history validation and deterministic timing aggregation."""
from collections import Counter,defaultdict
from si.bridge import HERE,read_json,root,sha
from wave_inversion import check
from experiments.revalue.check import validator
from .runner import inputs,measure
from .selector import ENGINES,learn,route,resume,old,SOURCE,TRAIN
from .seal import OUT,PLAN


def latency(samples):
    ordered = sorted(samples)
    return {f"p{p}":ordered[(len(ordered)*p+99)//100-1] for p in (50,95,99,100)}


def aggregate(rows):
    report = dict(states=len(rows),routes=dict(Counter(r["route"] for r in rows)),
                  expansions=sum(r["result"][2]["expanded"] for r in rows))
    for m in ("full","batch","auto"):
        samples = [t for r in rows for t in r["ns"][m]]
        totals = [sum(x) for x in zip(*(r["ns"][m] for r in rows),strict=True)]
        report[m] = dict(ns=totals,totalNs=sum(samples),**latency(samples),
                         calls=sum(sum(r["metrics"][m]["calls"].values()) for r in rows),
                         fuel=sum(r["metrics"][m]["fuel"] for r in rows))
    dispatch = [t for r in rows for t in r["dispatch"]]
    report["dispatch"] = dict(totalNs=sum(dispatch),**latency(dispatch))
    report["faster"] = all(a<min(b,c) for a,b,c in zip(*(report[m]["ns"] for m in ("auto","full","batch"))))
    report["tail"] = all(report["auto"][p]<min(report["full"][p],report["batch"][p]) for p in ("p95","p99"))
    return report


def audit():
    data = read_json(OUT/"measurements.json")
    policy = learn()
    check(policy==data["policy"],"Policy drift")
    saved,resumed = [read_json(OUT/(k+".json")) for k in ("saved","resumed")]
    sessions = {k:old.planner(m) for k,m in ENGINES.items()}
    expected,seen = set(),set()
    groups = defaultdict(list)
    validators = {}
    for row,(name,args) in zip(data["rows"],inputs(),strict=True):
        lines,pool,cur,free,left = args
        if name not in validators:
            validators[name] = validator(lines)
        verify = validators[name]
        key = root("a11-input",dict(lines=lines,pool=pool,cur=cur,free=free,left=left))
        check(key not in seen and row["name"]==name,"Repeated or wrong state")
        seen.add(key)
        a,v,stats = row["result"]
        check(stats["contextRoot"]==key,"Wrong decision")
        verify(tuple(pool),cur,left,"live48",a,v,stats)
        label = route(policy,pool,left)
        check(row["route"]==label and row["metrics"]["auto"]==row["metrics"][label],"Route drift")
        for m in ("full","batch"):
            result,cost,_,_,_,start = measure(m,sessions,policy,args)
            check(result==row["result"] and cost==row["metrics"][m],"Reference drift")
            if m==label and stats["expanded"]>8:
                expected.add(key)
                snap = resume(sessions,policy,start,key,8)
                check(snap==saved[key] and snap["decision"][3] is not None,"Missing pending job")
                verify(tuple(pool),cur,left,"live8",*ENGINES[m].summarize(snap))
                check(resume(sessions,policy,start,key,48)==resumed[key],"Continuation drift")
        check(set(row["ns"])=={"auto","full","batch"},"Missing mode")
        for times in row["ns"].values():
            check(len(times)==6 and all(type(t) is int and t>0 for t in times),"Timer drift")
        check(all(0<=d<=n for d,n in zip(row["dispatch"],row["ns"]["auto"],strict=True)),"Dispatch drift")
        groups[name].append(row)
        groups["route_"+label].append(row)
    check(set(saved)==set(resumed)==expected and expected,"Checkpoint coverage")
    paths = [SOURCE,TRAIN,*sorted((HERE/"experiments/routing").glob("*.py")),
             *[HERE/"experiments"/f for f in ("batch/runner.py","batch/selector.py","batch/seal.py",
                "revalue/selector.py","revalue/check.py","horizon/replay.py")],
             *[OUT/(k+".json") for k in ("seal","measurements","saved","resumed")]]
    return dict(status="PASS_BOUNDED",policy=policy,setupNs=data["setupNs"],resumed=len(expected),
                digest=root("a14-bundle",saved),total=aggregate(data["rows"]),
                groups={k:aggregate(v) for k,v in groups.items()},
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in paths})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A14 archive drift")
    print("PASS_BOUNDED A14")

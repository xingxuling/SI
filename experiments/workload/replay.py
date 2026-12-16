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
    for m in ("shared","batch","auto"):
        samples = [t for r in rows for t in r["ns"][m]]
        totals = [sum(x) for x in zip(*(r["ns"][m] for r in rows),strict=True)]
        report[m] = dict(ns=totals,totalNs=sum(samples),**latency(samples),
                         calls=sum(sum(r["metrics"][m]["calls"].values()) for r in rows),
                         fuel=sum(r["metrics"][m]["fuel"] for r in rows))
    dispatch = [t for r in rows for t in r["dispatch"]]
    report["dispatch"] = dict(totalNs=sum(dispatch),**latency(dispatch))
    grouping = [t for r in rows for t in r["grouping"]]
    report["grouping"] = dict(totalNs=sum(grouping),**latency(grouping))
    report["structure"] = {k:sum(r["structure"][k] for r in rows) for k in ("requests","distinct","partitions")}
    auto = report["auto"]
    for mode in ("batch","shared"):
        base = report[mode]
        report["vs_"+mode] = dict(total=auto["totalNs"]<base["totalNs"],
            allPasses=all(a<b for a,b in zip(auto["ns"],base["ns"],strict=True)),
            p95=auto["p95"]<base["p95"],p99=auto["p99"]<base["p99"])
    return report


def inventory(args):
    # Independent counting without access to planner candidates or deep scores.
    lines,pool,cur,free,left = args
    requests = []
    work = 0
    for p in free:
        groups = [[i for i in pool if lines[i][p]==v] for v in dict.fromkeys(lines[i][p] for i in pool)]
        if len(groups)<2:
            continue
        for g in groups:
            if len(g)==1:
                continue
            options = []
            for q in free:
                if p!=q and 2+2*(p//4!=cur)+2*(q//4!=p//4)<=left:
                    work += 1
                    sizes = tuple(Counter(lines[i][q] for i in g).values())
                    if sizes not in options:
                        options.append(sizes)
            if options:
                requests.append(tuple(options))
    return dict(requests=len(requests),distinct=len(set(requests)),partitions=work)


def audit():
    data = read_json(OUT/"measurements.json")
    policy = learn()
    check(policy==data["policy"],"Policy drift")
    bundles = {n:[read_json(OUT/f"{k}{n}.json") for k in ("saved","resumed")] for n in (1,8)}
    sessions = {k:old.planner(m) for k,m in ENGINES.items()}
    expected,seen = {1:set(),8:set()},set()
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
        structure = inventory(args)
        check(structure==row["structure"] and structure["requests"]==row["metrics"]["full"]["calls"].get("ceiling",0),"Workload mismatch")
        label = route(policy,structure["requests"])
        check(label==row["route"],"Route drift")
        for m in ("full","batch","shared","auto"):
            result,cost,_,_,_,start,_,_ = measure(m,sessions,policy,args)
            check(result==row["result"] and cost==row["metrics"][m],"Reference drift")
        for n,(saved,resumed) in bundles.items():
            if stats["expanded"]>n:
                expected[n].add(key)
                snap = resume(sessions,policy,start,key,n)
                check(snap==saved[key] and snap["decision"][3] is not None,"Missing pending job")
                verify(tuple(pool),cur,left,f"live{n}",*ENGINES[label].summarize(snap))
                check(resume(sessions,policy,start,key,48)==resumed[key],"Continuation drift")
        check(set(row["ns"])=={"auto","shared","batch"},"Missing mode")
        for times in row["ns"].values():
            check(len(times)==6 and all(type(t) is int and t>0 for t in times),"Timer drift")
        check(all(0<=d and 0<=g and d+g<=n for d,g,n in zip(row["dispatch"],row["grouping"],row["ns"]["auto"],strict=True)),"Dispatch drift")
        groups[name].append(row)
        groups["route_"+label].append(row)
    for n,(saved,resumed) in bundles.items():
        check(set(saved)==set(resumed)==expected[n],"Checkpoint coverage")
    paths = [SOURCE,TRAIN,*sorted((HERE/"experiments/workload").glob("*.py")),
             *[HERE/"experiments"/f for f in ("batch/runner.py","batch/selector.py","batch/seal.py",
                "revalue/selector.py","revalue/check.py","horizon/replay.py")],
             *[OUT/(k+".json") for k in ("seal","measurements","saved1","resumed1","saved8","resumed8")]]
    return dict(status="PASS_BOUNDED",policy=policy,setupNs=data["setupNs"],resumed={str(n):len(v) for n,v in expected.items()},
                digest={str(n):root("a15-bundle",v[0]) for n,v in bundles.items()},total=aggregate(data["rows"]),
                groups={k:aggregate(v) for k,v in groups.items()},
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in paths})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A15 archive drift")
    print("PASS_BOUNDED A15")

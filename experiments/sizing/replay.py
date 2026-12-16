"""Recompute SI scores, independently check boundaries, decisions and cold resumes."""
from collections import Counter
from si.bridge import HERE,sha,read_json,root
from wave_inversion import check
from experiments.revalue.check import validator
from experiments.workload.replay import latency
from .runner import inputs,MODES
from .selector import measure,compile_table,batch,old,SOURCE,prepare
from .seal import OUT,PLAN

PHASES = ("groups","schedule","scoring","rank","advance")


def verify_cuts(mode,opts,ends):
    weights = [(sum(map(len,row))+len(row)+31)//32 for row in opts]
    start = 0
    for end in ends:
        check(start<end<=len(opts),"Skipped or empty batch")
        if mode=="auto":
            used = sum(weights[start:end])
            check(used<=64 and (end==len(opts) or used+weights[end]>64),"Nonmaximal batch")
        else:
            check(end==min(len(opts),start+int(mode[5:])),"Fixed boundary")
        start = end
    check(start==len(opts),"Missing tail")


def aggregate(workers,mode):
    samples,totals,tails = [],[],[]
    for w in workers:
        passes = list(zip(*(r["times"][mode] for r in w["rows"]),strict=True))
        check(len(passes)==2,"Worker coverage")
        paired = []
        for stream in passes:
            for phases in stream:
                check(len(phases)==5 and all(type(t) is int and t>=0 for t in phases),"Timer drift")
            samples.extend(stream)
            times = list(map(sum,stream))
            totals.append(sum(times))
            paired.extend(times)
        tails.append(latency(paired)["p99"])
    phases = {name:sum(values) for name,values in zip(PHASES,zip(*samples),strict=True)}
    sizes = Counter()
    for row in workers[0]["rows"]:
        ends = row["cost"][mode]["ends"]
        sizes.update(b-a for a,b in zip([0]+ends,ends))
    slow = sorted(samples,key=sum,reverse=True)[:1+len(samples)//100]
    return dict(samples=len(samples),totalNs=sum(totals),passes=totals,workerP99=tails,
                phaseNs=phases,tailPhaseNs={k:sum(v) for k,v in zip(PHASES,zip(*slow),strict=True)},
                batches={str(k):v for k,v in sorted(sizes.items())},**latency(list(map(sum,samples))))


def audit():
    table,policy = compile_table()
    workers = [read_json(OUT/f"worker{i}.json") for i in range(3)]
    check(all(w["policy"]==policy for w in workers),"Scheduler drift")
    bundles = {n:[read_json(OUT/f"{k}{n}.json") for k in ("saved","resumed")] for n in (1,8)}
    expected = {1:set(),8:set()}
    s = old.planner(batch)
    validators,seen = {},set()
    count = changed = expanded = 0
    for (name,args),*rows in zip(inputs(),*(w["rows"] for w in workers),strict=True):
        lines,pool,cur,free,left = args
        if name not in validators:
            validators[name] = validator(lines)
        verify = validators[name]
        result,cost,_,start,final = measure("auto",s,table,args)
        key = start["contextRoot"]
        check(key not in seen,"Repeated state")
        seen.add(key)
        check(all(r["result"]==result and r["name"]==name and r["cost"]==rows[0]["cost"] for r in rows),"Cross-worker drift")
        check(cost==rows[0]["cost"]["auto"],"Cost drift")
        opts = list(dict.fromkeys(prepare(*args)[2]))
        for mode in MODES:
            metric = rows[0]["cost"][mode]
            verify_cuts(mode,opts,metric["ends"])
            check(metric["calls"].get("floors",0)==len(metric["ends"]),"Wrong call count")
        changed += int(cost["ends"]!=rows[0]["cost"]["fixed32"]["ends"])
        verify(tuple(pool),cur,left,"live48",*result)
        count += 1
        expanded += len(final["history"])
        for n,(saved,resumed) in bundles.items():
            if len(final["history"])>n:
                expected[n].add(key)
                snap = batch.advance(s,start,n,key)
                verify(tuple(pool),cur,left,f"live{n}",*batch.summarize(snap))
                check(saved[key]==snap and resumed[key]==final,"Resume drift")
    for n,(saved,resumed) in bundles.items():
        check(set(saved)==set(resumed)==expected[n],"Wrong resume coverage")
    check(expected[1] and changed,"Insufficient coverage")
    metrics = {m:aggregate(workers,m) for m in MODES}
    a = metrics["auto"]
    comparison = {}
    for m in MODES[:2]:
        b = metrics[m]
        comparison[m] = {k:a[k]<b[k] for k in ("p95","p99","totalNs")}
        comparison[m]["consistentP99"] = a["p99"]<b["p99"] and all(x<y for x,y in zip(a["workerP99"],b["workerP99"]))
    paths = [SOURCE,batch.BATCH,batch.LIVE,batch.RULE,batch.SOURCE,batch.DEPTH,batch.REL,
             batch.OLD,batch.ANCESTOR,batch.FILTER,*sorted((HERE/"experiments/sizing").glob("*.py")),
             *[HERE/"experiments"/f for f in ("workload/selector.py","workload/replay.py","batch/runner.py",
                "batch/resume.py","batch/selector.py","revalue/check.py","horizon/replay.py","horizon/selector.py")],
             *[OUT/(k+".json") for k in ("seal","worker0","worker1","worker2","saved1","resumed1","saved8","resumed8")]]
    return dict(status="PASS_BOUNDED",policy=policy,setupNs=[w["setup"] for w in workers],
                states=count,expanded=expanded,changed=changed,metrics=metrics,comparison=comparison,
                resumes={str(n):dict(count=len(keys),digest=root("a13-bundle",bundles[n][0])) for n,keys in expected.items()},
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in paths})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A16 evidence drift")
    print("PASS_BOUNDED A16")

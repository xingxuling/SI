"""Recompute SI scores, independently check boundaries, decisions and cold resumes."""
from collections import Counter
from si.bridge import HERE,sha,read_json,root
from wave_inversion import check
from experiments.revalue.check import validator
from experiments.workload.replay import latency
from .runner import inputs,MODES
from .selector import measure,compile_table,batch,old,SOURCE,prepare,protocol
from experiments.reuse import deep
from experiments.rankcache.advance import advance
from experiments.rankcache.rank import compile_rank
from .bench import cold_indices
from experiments.sizing.replay import verify_cuts
from .seal import OUT,PLAN

PHASES = ("groups","schedule","scoring","rank","advance","release")


def aggregate(workers,mode):
    samples,totals,tails = [],[],[]
    for w in workers:
        passes = list(zip(*(r["times"][mode] for r in w["rows"]),strict=True))
        check(len(passes)==2,"Worker coverage")
        paired = []
        for stream in passes:
            for phases in stream:
                check(len(phases)==6 and all(type(t) is int and t>=0 for t in phases),"Timer drift")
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
    worker = []
    for w in workers:
        samples_w = [sum(t) for r in w["rows"] for t in r["times"][mode]]
        worker.append(dict(totalNs=sum(samples_w),**latency(samples_w)))
    detail = Counter()
    for w in workers:
        for row in w["rows"]:
            for times in row["details"][mode]:
                detail.update(times)
    return dict(workers=worker,detailsNs=dict(detail),samples=len(samples),totalNs=sum(totals),passes=totals,workerP99=tails,
                phaseNs=phases,tailPhaseNs={k:sum(v) for k,v in zip(PHASES,zip(*slow),strict=True)},
                batches={str(k):v for k,v in sorted(sizes.items())},**latency(list(map(sum,samples))))


def summarize(samples):
    return dict(count=len(samples),totalNs=sum(samples),**latency(samples))


def cold_audit(rows,policy):
    packets = {m:[] for m in MODES}
    for i,index in enumerate(cold_indices(len(rows))):
        pair = read_json(OUT/f"pair{i:03d}.json")
        check(pair["index"]==index and set(pair["modes"])==set(MODES),"Cold coverage")
        for m in MODES:
            sample = pair["modes"][m]
            check(sample["result"]==rows[index]["result"] and sample["cost"]==rows[index]["cost"][m],
                  "Cold decision changed")
            check(sample["policy"]==policy and len(sample["times"])==6 and
                  set(sample["setup"])=={"sizing","planner","evaluator","rank"},"Cold setup changed")
            phases = list(sample["setup"].values())+sample["times"]
            check(all(type(t) is int and t>=0 for t in phases) and sample["elapsed"]>=sum(phases),"Incomplete cold timer")
            packets[m].append(sample)
    cold = {}
    for j,m in enumerate(MODES):
        data = packets[m]
        elapsed = [r["elapsed"] for r in data]
        counts = {k:sum(r["setup"][k] for r in data) for k in data[0]["setup"]}
        phase = [sum(x) for x in zip(*(r["times"] for r in data),strict=True)]
        cold[m] = dict(**summarize(elapsed),first=summarize(elapsed[j::2]),second=summarize(elapsed[1-j::2]),
                       setupNs=counts,phaseNs=dict(zip(PHASES,phase,strict=True)),
                       processAndIoNs=sum(elapsed)-sum(counts.values())-sum(phase))
    return cold


def compare(a,b):
    return {k:dict(pooled=a[k]<b[k],workers=sum(x[k]<y[k] for x,y in zip(a["workers"],b["workers"])),
                   stable=a[k]<b[k] and all(x[k]<y[k] for x,y in zip(a["workers"],b["workers"])))
            for k in ("totalNs","p95","p99")}


def audit():
    protocol()
    table,policy = compile_table()
    rank,receipt = compile_rank()
    policy["rank"] = receipt
    workers = [read_json(OUT/f"worker{i}.json") for i in range(3)]
    check(all(w["policy"]==policy for w in workers),"Scheduler drift")
    bundles = {n:[read_json(OUT/f"{k}{n}.json") for k in ("saved","resumed")] for n in (1,8)}
    expected = {1:set(),8:set()}
    s = old.planner(batch)
    evaluator = old.planner(deep)
    comparisons,fuels = Counter(),Counter()
    validators,seen = {},set()
    count = changed = expanded = 0
    stops = Counter()
    for (name,args),*rows in zip(inputs(),*(w["rows"] for w in workers),strict=True):
        lines,pool,cur,free,left = args
        if name not in validators:
            validators[name] = validator(lines)
        verify = validators[name]
        baseline,basecost,_,initial,ref,_ = measure("a18",s,evaluator,table,rank,args)
        result,cost,_,start,final,_ = measure("a19",s,evaluator,table,rank,args)
        check(result==baseline and rows[0]["cost"]["a18"]==basecost,"Logical budget drift")
        for left_state,right_state in ((initial,start),(ref,final)):
            for k in ("jobs","actions","decision","memo","reuse","history","context","partitions"):
                check(left_state[k]==right_state[k],"Decision drift: "+k)
            check(left_state.get("leader")==right_state.get("leader"),"Leader drift")
        check(all(basecost[k]==cost[k] for k in ("ends","deepCalls","entries","reuse")),"Deep work changed")
        check(basecost["calls"].get("rerank",0)==int(bool(start["actions"])) and
              cost["calls"].get("rerank",0)==0,"Initial rank path changed")
        cc = cost["comparisons"]
        check(sum(cc[k] for k in ("hits","invalid","cold"))==
              max(0,len(start["actions"])-1)*2*(1+len(final["history"])),"Lost comparison")
        stops[str(start["decision"][0]) if isinstance(start["decision"][0],str) else "action"] += 1
        comparisons.update(cc)
        for key_sig,value in final["memo"].items():
            expected_value = max(g.split(",").count("1") for g in key_sig.split("|"))
            check(value==expected_value,"Memo score drift")
        for mode in MODES:
            fuels[mode] += rows[0]["cost"][mode]["fuel"]
        key = start["contextRoot"]
        check(key not in seen,"Repeated state")
        seen.add(key)
        check(all(r["result"]==result and r["name"]==name and r["cost"]==rows[0]["cost"] for r in rows),"Cross-worker drift")
        check(cost==rows[0]["cost"]["a19"],"Cost drift")
        opts = list(dict.fromkeys(prepare(*args)[2]))
        for mode in MODES:
            metric = rows[0]["cost"][mode]
            verify_cuts("auto",opts,metric["ends"])
            check(metric["calls"].get("floors",0)==len(metric["ends"]),"Wrong call count")
        changed += int(cc["hits"]>0)
        verify(tuple(pool),cur,left,"live48",*result)
        count += 1
        expanded += len(final["history"])
        for n,(saved,resumed) in bundles.items():
            if len(final["history"])>n:
                expected[n].add(key)
                snap = advance(s,evaluator,rank,start,n,key)
                verify(tuple(pool),cur,left,f"live{n}",*batch.summarize(snap))
                check(saved[key]==snap and resumed[key]==final,"Resume drift")
    for n,(saved,resumed) in bundles.items():
        check(set(saved)==set(resumed)==expected[n],"Wrong resume coverage")
    check(expected[1] and changed,"Insufficient coverage")
    metrics = {m:aggregate(workers,m) for m in MODES}
    cold = cold_audit(workers[0]["rows"],policy)
    for m in MODES:
        metrics[m]["withSetupNs"] = metrics[m]["totalNs"]+sum(sum(w["setup"].values()) for w in workers)
    comparison = dict(warm=compare(metrics["a19"],metrics["a18"]),
                      cold={k:cold["a19"][k]<cold["a18"][k] for k in ("totalNs","p95","p99")})
    paths = [HERE/"examples/reuse.si",HERE/"examples/sizing.si",SOURCE,batch.BATCH,batch.LIVE,batch.RULE,batch.SOURCE,batch.DEPTH,batch.REL,
             batch.OLD,batch.ANCESTOR,batch.FILTER,*sorted((HERE/"experiments/first_rank").glob("*.py")),
             *[OUT/f"pair{i:03d}.json" for i in range(PLAN["coldPairs"])],
             *[HERE/"experiments"/f for f in ("rankcache/selector.py","rankcache/advance.py","rankcache/rank.py","rankcache/resume.py","reuse/selector.py","reuse/deep.py","sizing/selector.py","sizing/replay.py","sizing/seal.py","workload/selector.py","workload/replay.py","batch/runner.py",
                "batch/resume.py","batch/selector.py","revalue/check.py","horizon/replay.py","horizon/selector.py")],
             *[OUT/(k+".json") for k in ("seal","worker0","worker1","worker2","saved1","resumed1","saved8","resumed8")]]
    return dict(status="PASS_BOUNDED",policy=policy,setupNs=[w["setup"] for w in workers],
                states=count,expanded=expanded,cacheStates=changed,comparisons=dict(comparisons),cold=cold,initial=dict(stops),fuel=dict(fuels),metrics=metrics,comparison=comparison,
                resumes={str(n):dict(count=len(keys),digest=root("a18-bundle",bundles[n][0])) for n,keys in expected.items()},
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in paths})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A19 evidence drift")
    print("PASS_BOUNDED A19")

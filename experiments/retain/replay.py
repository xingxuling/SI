"""Verify cold, short-session and warm records without re-timing them."""
from collections import Counter
from si.bridge import HERE,read_json,root,sha
from wave_inversion import check
from experiments.first_rank.replay import aggregate,compare,summarize
from experiments.first_rank.selector import measure
from experiments.revalue.check import validator
from experiments.rankcache.advance import advance
from experiments.reuse.deep import batch
from .bench import start,protocol,inputs,cold_indices,MODES,FILE
from .seal import PLAN,OUT
from .failures import CASES


def startup(rows,artifact):
    sessions = {m:[] for m in MODES}
    for i,index in enumerate(cold_indices(len(rows))):
        pair = read_json(OUT/f"pair{i:03d}.json")
        check(pair["index"]==index and set(pair["modes"])==set(MODES),"Wrong cold cohort")
        expected = [rows[(index+j)%len(rows)] for j in range(PLAN["sessionSize"])]
        keys = [root("a20-result",[r["result"],r["cost"]["a23"]]) for r in expected]
        for m,packet in pair["modes"].items():
            check(packet["policy"]==artifact["policy"] and packet["keys"]==keys,"Session decision drift")
            times = packet["arrival"]
            setup = packet["setup"]
            check(setup["route"]==("retain" if m=="a24" else "memo"),"Wrong startup path")
            init = sum(v for k,v in setup.items() if k!="route")
            check(times[0]==packet["first"] and len(times)==len(keys) and
                  times[-1]<=packet["elapsed"],"Incomplete process times")
            for t,prev,parts in zip(times,[init]+times[:-1],packet["phases"],strict=True):
                check(len(parts)==6 and all(type(v) is int and v>=0 for v in parts)
                      and t-prev>=sum(parts),"Missing setup or dispatch cost")
            initialized = False
            previous = 0
            bound = [0,0]
            for row,ns,parts,current in zip(expected,packet["init"],packet["phases"],packet["binding"],strict=True):
                cost = row["cost"]["a23"]
                initialized |= bool(cost["calls"] or cost["deepCalls"])
                check((ns>0)==initialized and ns>=0 and
                      (ns==previous if previous else ns<=sum(parts)), "First use drift")
                check(len(current)==2 and ns-previous+sum(current)-sum(bound)<=sum(parts),"Binding timer drift")
                for old,new,k in zip(bound,current,("calls","deepCalls")):
                    check(new>=0 and (new==old if old else (new>0)==bool(cost[k])),"Rebinding drift")
                bound = current
                previous = ns
            sessions[m].append(packet)
    report = {}
    for j,m in enumerate(MODES):
        group = sessions[m]
        generation = artifact["elapsed"]
        setup = Counter()
        for item in group:
            setup.update({k:v for k,v in item["setup"].items() if k!="route"})
        metrics = dict(bindingNs=[sum(p["binding"][-1][i] for p in group) for i in range(2)],coldUsed=sum(p["init"][0]>0 for p in group),
                       sessionsUsed=sum(p["init"][-1]>0 for p in group),
                       firstUseNs=sum(p["init"][-1] for p in group),setupNs=dict(setup),generationNs=generation)
        for label,field in (("cold","first"),("short","elapsed")):
            ns = [r[field] for r in group]
            # Treat a new installation as a single build charged to the first session.
            adjusted = [ns[0]+generation,*ns[1:]]
            metrics[label] = dict(**summarize(ns),withGeneration=summarize(adjusted),
                firstInstallNs=adjusted[0],runFirst=summarize(ns[j::2]),runSecond=summarize(ns[1-j::2]))
        metrics["coldByDemand"] = {}
        for label, needed in (("used",True),("skipped",False)):
            ns = [p["first"] for p,q in zip(group,sessions["a24"],strict=True)
                  if bool(q["init"][0])==needed]
            check(ns, "Missing demand cohort")
            metrics["coldByDemand"][label] = summarize(ns)
        report[m] = metrics
    return report


def audit():
    protocol()
    artifact = read_json(FILE.parent/"generation.json")
    check(sha(FILE)==PLAN["artifact"]==artifact["digest"] and FILE.stat().st_size==artifact["bytes"],"Bundle changed")
    check(artifact["elapsed"]>=artifact["build"]+artifact["save"]+artifact["verifyAndLoad"],"Generation clock")
    workers = [read_json(OUT/f"worker{i}.json") for i in range(5)]
    env = {}
    for m in MODES:
        env[m],policy,info = start(m,artifact["digest"])
        route = "retain" if m=="a24" else "memo"
        check(policy==artifact["policy"] and info["route"]==route,"Policy drift")
        for w in workers:
            entry = w["setup"][m]
            check(w["policy"]==policy and entry["route"]==route and
                  entry["elapsed"]>=sum(v for k,v in entry.items() if k not in ("route","elapsed","firstUse","bindings")),"Warm setup drift")
    for a,b in zip(env["a23"][:2],env["a24"][:2]):
        check(a.current["imageRoot"]==b.current["imageRoot"] and a.inner._image==b.inner._image,"Execution image changed")
    check(env["a23"][2:]==env["a24"][2:],"Generated tables changed")
    s,evaluator,_,rank = env["a24"]
    bundles = {n:[read_json(OUT/f"{k}{n}.json") for k in ("saved","resumed")] for n in (1,8)}
    expected,validators,seen = {1:set(),8:set()},{},set()
    totals = Counter()
    for (name,args),*rows in zip(inputs(),*(w["rows"] for w in workers),strict=True):
        lines,pool,cur,free,left = args
        if name not in validators:
            validators[name] = validator(lines)
        verify = validators[name]
        ref = measure("a19",*env["a23"],args)
        result,cost,_,initial,final,_ = measure("a19",*env["a24"],args)
        check((ref[0],ref[1],ref[3],ref[4])==(result,cost,initial,final),"Compiled vs loaded mismatch")
        check(all(r["result"]==result and r["name"]==name and r["cost"]==dict.fromkeys(MODES,cost)
                  for r in rows),"Trial drift")
        key = initial["contextRoot"]
        check(key not in seen,"Duplicate context")
        seen.add(key)
        verify(tuple(pool),cur,left,"live48",*result)
        totals.update(states=1,expanded=len(final["history"]),partitions=final["partitions"],fuel=cost["fuel"])
        for n,(saved,resumed) in bundles.items():
            if len(final["history"])>n:
                expected[n].add(key)
                snap = advance(s,evaluator,rank,initial,n,key)
                verify(tuple(pool),cur,left,f"live{n}",*batch.summarize(snap))
                check(saved[key]==snap and resumed[key]==final,"Incremental restore drift")
    for n,(saved,resumed) in bundles.items():
        check(set(saved)==set(resumed)==expected[n],"Checkpoint coverage")
    check(expected[1],"No pending work")
    rows = workers[0]["rows"]
    failures = read_json(OUT/"failures.json")
    sample = rows[failures["index"]]
    key = root("a20-result",[sample["result"],sample["cost"]["a23"]])
    check(failures["direct"]["key"]==key and failures["direct"]["setup"]["route"]=="retain"
          and set(failures["cases"])==set(CASES),"Direct or failure coverage drift")
    for name,case in failures["cases"].items():
        check(case["key"]==key and case["setup"]["route"]=="fallback" and
              case["setup"]["reason"]==CASES[name],"Wrong fallback")
    warm = {m:aggregate(workers,m) for m in MODES}
    for m in MODES:
        def overhead(w):
            entry = w["setup"][m]
            check(entry["firstUse"]>0 and len(entry["bindings"])==2 and all(v>0 for v in entry["bindings"]),"Missing warm first use")
            return entry["elapsed"]+entry["firstUse"]+sum(entry["bindings"])
        warm[m]["withSetupNs"] = warm[m]["totalNs"]+sum(map(overhead,workers))
        warm[m]["withGenerationNs"] = warm[m]["withSetupNs"]+(artifact["elapsed"])
        # Additional accounting view: assign setup to the first measured
        # request per worker and artifact creation to the very first one.
        adjusted = []
        for i,w in enumerate(workers):
            series = [sum(r["times"][m][turn]) for turn in range(2) for r in w["rows"]]
            series[0] += overhead(w)

            adjusted.extend(series)
        warm[m]["withSetup"] = summarize(adjusted)
        adjusted[0] += artifact["elapsed"]
        warm[m]["withGeneration"] = summarize(adjusted)
        check(sum(adjusted)==warm[m]["withGenerationNs"],"Warm overhead mismatch")
    for m in MODES:
        groups = {"noCall":[], "single":[], "multiple":[]}
        for worker in workers:
            for row in worker["rows"]:
                cost = row["cost"][m]
                calls = sum(cost["calls"].values()) + sum(cost["deepCalls"].values())
                group = "noCall" if calls == 0 else "single" if calls == 1 else "multiple"
                groups[group].extend(sum(t) for t in row["times"][m])
        warm[m]["byCalls"] = {group:summarize(series) for group,series in groups.items() if series}
        check(sum(map(len,groups.values()))==warm[m]["samples"],"Missing strata")
    for m in MODES:
        for i,label in enumerate(("firstAll","repeatAll")):
            groups = [[sum(row["times"][m][i]) for row in w["rows"]] for w in workers]
            warm[m][label] = dict(**summarize(sum(groups,[])),workers=list(map(summarize,groups)))
    sessions = startup(rows,artifact)
    comparison = dict(warm=compare(warm["a24"],warm["a23"]))
    from .profile import multiple
    profile = read_json(OUT/"profile.json")
    complex_count = sum(map(multiple,rows))
    for m in MODES:
        check(len(profile[m])==2,"Diagnostic coverage")
        for g in profile[m]:
            check(g["count"]==complex_count and g["cpu"]+g["waitEstimate"]==g["wall"],"Profile balance")
        for label,turns in (("complex",(0,1)),("novel",(0,)),("repeat",(1,))):
            grouped = [[sum(row["times"][m][t]) for row in w["rows"] if multiple(row) for t in turns] for w in workers]
            warm[m][label] = dict(**summarize(sum(grouped,[])),workers=list(map(summarize,grouped)))
    for label in ("complex","novel","repeat","firstAll","repeatAll"):
        comparison[label] = compare(warm["a24"][label],warm["a23"][label])
    memory = read_json(OUT/"memory.json")
    digest = root("a24-memory",[root("a20-result",[r["result"],r["cost"]["a23"]]) for r in rows]*2)
    for m in MODES:
        check(len(memory[m])==3,"Wrong memory trials")
        for r in memory[m]:
            check(r["digest"]==digest and r["peakRSS"]>=r["peakBefore"]>=r["before"] and
                  r["route"]==("retain" if m=="a24" else "memo"),"Memory evidence drift")
    for w in workers:
        for t,pair in enumerate(w["cache"],1):
            for m in MODES:
                for item,k in zip(pair[m],("calls","deepCalls"),strict=True):
                    logical = sum(sum(row["cost"][m][k].values()) for row in rows)
                    check(item["hits"]+item["misses"]==t*logical and item["size"]<=192,"Cache accounting")
                    check(item["size"]+item["evictions"]+item["skips"]==item["misses"]
                          and item["peak"]<=384*1024,"Retention accounting")
        check(w["cache"]==workers[0]["cache"],"Cache drift")
    for label in ("cold","short"):
        comparison[label] = {k:sessions["a24"][label][k]<sessions["a23"][label][k]
                             for k in ("totalNs","p95","p99")}
    paths = [OUT/"memory.json",OUT/"prices.json",HERE/"examples/retention.si",HERE/"experiments/tail/backend.py",OUT/"profile.json",OUT/"indices.json",HERE/"experiments/bound/backend.py",HERE/"experiments/lazy/backend.py",FILE,FILE.parent/"generation.json",HERE/"experiments/artifact/bundle.py",*sorted((HERE/"experiments/retain").glob("*.py")),
             *[OUT/f"pair{i:03d}.json" for i in range(PLAN["coldPairs"])],
             *[OUT/f"{k}.json" for k in ("seal","worker0","worker1","worker2","worker3","worker4",
                "saved1","resumed1","saved8","resumed8","failures")],
             *[HERE/"experiments"/p for p in ("first_rank/replay.py","horizon/replay.py","revalue/check.py")]]
    return dict(status="PASS_BOUNDED",generation=artifact,memory=memory,profile=profile,cache=workers[0]["cache"],work=dict(totals),warm=warm,sessions=sessions,
                setupNs=[w["setup"] for w in workers],comparison=comparison,failures=list(CASES),
                resumes={str(n):dict(count=len(keys),digest=root("a18-bundle",bundles[n][0])) for n,keys in expected.items()},
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in paths})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A24 archive drift")
    print("PASS_BOUNDED A24")

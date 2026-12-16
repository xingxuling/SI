"""A12 independent branch scoring, accounting, and replay."""
from collections import Counter
from si.bridge import HERE,read_json,sha,root
from si.core import Session
from wave_inversion import check,inventory
from experiments.design.replay import optimum
from experiments.horizon.replay import reference
from .selector import DELTA,SOURCE,REL,ANCESTOR,FILTER,OLD,DEPTH,RULE,LIVE,build,decide,begin,advance,summarize
from .runner import PLAN,OUT,PIN,OLD_PLAN,A11


from experiments.revalue.check import validator


def audit():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Bad seal")
    keys,tapes,tables = reference(PLAN)
    check(len(keys)==54 and tapes==read_json(OUT/"tapes.json"),"Wave drift")
    check([inventory(k) for k in keys]==[m for m,_ in read_json(OUT/"operators.json")],"Catalog drift")
    old = reference(OLD_PLAN)[2]
    tables.update({"old-"+k:old[k] for k in ("swell","edge")})
    timing = read_json(OUT/"timing.json")
    validators = {k:validator(v) for k,v in tables.items()}
    s = Session()
    image = s.adopt(read_json(OUT/"image.json"))
    check(build(s)==image,"Planner changed")
    native = read_json(OUT/"native.json")
    calls = read_json(OUT/"calls.json")
    index,work = {},{}
    saved,resumed = (read_json(OUT/f"{k}.json") for k in ("saved","resumed"))
    tested = set()
    check(set(saved)==set(resumed) and saved,"Missing checkpoints")
    for j,(name,mode,pool,cur,avail,left,p,score,stats) in enumerate(calls):
        state = (name,mode,tuple(pool),cur,tuple(avail),left)
        check(state not in index,"Duplicate state")
        index[state] = j
        check(decide(s,tables[name],mode,pool,cur,avail,left)==(p,score,stats),"SI drift")
        validators[name](tuple(pool),cur,left,mode.replace("delta","live"),p,score,stats)
        check(native[f"row.p{j}"]==(p if isinstance(p,str) else f"p{p}"),"Native mismatch")
        if mode=="delta8" and stats["pending"]:
            digest = stats["contextRoot"]
            base = begin(s,tables[name],pool,cur,avail,left)
            check(base["contextRoot"]==digest and saved[digest]==advance(s,base,8,digest),"Checkpoint drift")
            full = advance(s,base,48,digest)
            check(full==resumed[digest],"8+40 differs from 48")
            validators[name](tuple(pool),cur,left,"live48",*summarize(full))
            tested.add(digest)
        if mode.startswith("delta"):
            prior = calls[index[name,"live"+mode[5:],*state[2:]]]
            check(prior[6:8]==[p,score] and all(stats[k]==v for k,v in prior[8].items()
                  if k!="fuel"),"Different decision or expansion path")
        if name.startswith("old-"):
            continue
        costs = work.setdefault(mode,Counter())
        costs.update(selectorNs=timing["selectorNs"][j])
        if mode.startswith("delta"):
            costs.update(updates=stats["updates"],duels=stats["duels"])
        if mode.startswith(("live","delta")):
            history = stats["history"]
            costs.update(dict(pruned=len(stats["pruned"]),
                              reallocations=sum(a[2]!=b[2] for a,b in zip(history,history[1:])),
                              leaderChanges=sum(a[0]!=b[0] for a,b in zip(history,history[1:]))))
        costs.update(dict(states=1,selectorFuel=stats["fuel"],partitions=stats["partitions"],
                          eligible=stats["eligible"],expanded=stats["expanded"],
                          pendingJobs=len(stats.get("pending",[]))))
    used,choices = set(),{}
    def verify(row):
        name,b,mode,target,events,stop,ref = row
        lines = tables[name]
        pool,avail,cur,left = list(range(54)),list(range(12)),0,b
        check(events and events[0][0]==0,"Required first probe missing")
        for j in range(len(events)+1):
            end = j==len(events)
            p = stop if end else events[j][0]
            key = ref if end else events[j][-1]
            if len(pool)==1:
                check(end and stop=="unique" and key is None,"Wrong stop")
                break
            if j and mode!="oracle":
                check(key==index[name,mode,tuple(pool),cur,tuple(avail),left],"Invalid call")
                used.add(key)
                check(calls[key][6]==p,"Bad action")
            elif mode=="oracle":
                state = (name,b,tuple((e[0],e[1]) for e in events[:j]))
                check(choices.setdefault(state,p)==p and (not end or p=="stop"),"Oracle leakage")
            if end:
                break
            check(p in avail,"Repeated")
            avail.remove(p)
            left -= 1 if cur==p//4 else 3
            cur = p//4
            pool = [i for i in range(54) if all(lines[i][q]==lines[target][q] for q in range(12) if q not in avail)]
            check(left>=0 and events[j][1:4]==[lines[target][p],left,pool],"Inverse or cost mismatch")
        return len(pool),b-left

    regression = read_json(OUT/"regression.json")
    check(tested==set(saved),"Unused checkpoint")
    archive = {(n,m,t):row for row in read_json(A11/"trials.json")
               for n,b,m,t in [row[:4]] if b==6}
    expected = [(k,m,t) for k,t in (("swell",9),("edge",43)) for m in PLAN["modes"]]
    regression_costs = {}
    def path(row):
        return [[e[:4] for e in row[4]],row[5]]
    for (k,m,t),row in zip(expected,regression,strict=True):
        check(row[:4]==["old-"+k,6,m,t],"Wrong historical case")
        n,cost = verify(row)
        check(path(row)==path(archive[k,m.replace("delta","live"),t]),"A11 path changed")
        regression_costs[k+"."+m] = dict(remaining=n,spent=cost,actions=[e[0] for e in row[4]])
    trials = read_json(OUT/"trials.json")
    stream = iter(trials)
    totals,groups,pairs,examples = {},{},{},{}
    for name in PLAN["scenarios"]:
        exact = optimum(tables[name])
        for b in PLAN["budgets"]:
            results = {}
            for m in PLAN["modes"]:
                for t in range(54):
                    row = next(stream)
                    check(row[:4]==[name,b,m,t],"Missing trial")
                    n,cost = verify(row)
                    results[m,t] = row
                    for store,label in ((totals,m),(groups,name+"."+m)):
                        counts = store.setdefault(str(b),{}).setdefault(label,{})
                        for k,v in (("unique",int(n==1)),("spent",cost),("reads",len(row[4])),
                                    ("switches",(cost-len(row[4]))//2),("remaining",n),
                                    ("abstain",int(row[5]=="abstain")),("pending",int(row[5]=="pending"))):
                            counts[k] = counts.get(k,0)+v
                        counts["worst"] = max(counts.get("worst",0),n)
            best = groups[str(b)][name+".oracle"]
            check(exact(b)==(best["unique"],best["spent"]),"Not optimal")
            for t in range(54):
                for m in ("8","48"):
                    check(path(results["live"+m,t])==path(results["delta"+m,t]),"Trajectory drift")
                    if m!="8":
                        continue
                    a,c = results["gain8",t],results["delta8",t]
                    outcome = "same" if (a[5]=="unique")==(c[5]=="unique") else ("win" if c[5]=="unique" else "loss")
                    counts = pairs.setdefault(str(b),{}).setdefault(m,{})
                    counts[outcome] = counts.get(outcome,0)+1
                    if outcome!="same":
                        examples.setdefault(m+"-"+outcome,[a,c])
    check(next(stream,None) is None and used==set(range(len(calls))),"Coverage drift")
    files = [DELTA,OUT/"timing.json",*sorted((HERE/"experiments/incremental").glob("*.py")),SOURCE,REL,OLD,FILTER,ANCESTOR,DEPTH,RULE,LIVE,HERE/"wave_inversion.py",A11/"tapes.json",A11/"trials.json",
             OUT/"saved.json",OUT/"resumed.json",*sorted((HERE/"experiments/revalue").glob("*.py")),
             *sorted((HERE/"experiments/allocation").glob("*.py")),
             *sorted((HERE/"experiments/horizon").glob("*.py")),
             *sorted((HERE/"experiments/design").glob("*.py")),
             *sorted((HERE/"experiments/depth").glob("*.py")),
             *[OUT/n for n in ("seal.json","operators.json","tapes.json","image.json","calls.json",
                               "trials.json","native.json","regression.json")],
             *[OUT/f"h{j}.{ext}" for j in range(0,len(calls),300) for ext in ("rcl","rbc")]]
    return dict(status="PASS_BOUNDED",trials=len(trials),budgets=totals,byScenario=groups,
                paired=pairs,examples=examples,regression=regression_costs,
                resume=dict(**{k:v for k,v in timing.items() if k!="selectorNs"},cases=len(saved),savedDigest=root("a12-bundle",saved),
                            resumedDigest=root("a12-bundle",resumed)),
                work={k:dict(v) for k,v in work.items()},
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in files})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A12 archive changed")
    print("PASS_BOUNDED A12")

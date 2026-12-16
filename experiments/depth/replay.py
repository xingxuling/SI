"""A9 independent action-tree scoring, accounting, and replay."""
from collections import Counter
from functools import cache
from si.bridge import HERE,read_json,sha
from si.core import Session
from wave_inversion import check,inventory
from experiments.design.replay import optimum
from experiments.horizon.replay import reference
from .selector import SOURCE,REL,ANCESTOR,FILTER,OLD,DEPTH,build,decide
from .runner import PLAN,OUT,PIN,OLD_PLAN,A8


def verifier(lines):
    @cache
    def tree(pool,current,left,depth):
        ranks = []
        required = 0
        split = False
        # A column read earlier must be constant over the current pool.
        for p in range(12):
            outcomes = {lines[i][p] for i in pool}
            if len(outcomes)<2:
                continue
            split = True
            fee = 1 if current==p//4 else 3
            if fee>left:
                continue
            value = immediate = 0
            for v in outcomes:
                part = tuple(i for i in pool if lines[i][p]==v)
                if len(part)==1:
                    value += 1
                    immediate += 1
                else:
                    required += int(left-fee>=2)
                    if depth>1 and left>fee:
                        value += tree(part,p//4,left-fee,depth-1)[1]
            ranks.append((-value,-immediate,fee,p))
        if not ranks:
            return ("budget" if split else "ambiguous"),0,0
        score,_,_,p = min(ranks)
        return p,-score,required

    def validate(pool,current,left,mode):
        p,v,need = tree(pool,current,left,2)
        deep = isinstance(p,int) and (mode=="three" or
               (mode in PLAN["caps"] and v<len(pool) and 0<need<=PLAN["caps"][mode]))
        if deep:
            p,v,_ = tree(pool,current,left,3)
        if isinstance(p,int) and v==0 and mode!="two":
            p = "abstain"
        return p,v,need,need if deep else 0,3 if deep else 2
    return validate


def audit():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Bad seal")
    keys,tapes,tables = reference(PLAN)
    check(len(keys)==54 and tapes==read_json(OUT/"tapes.json"),"Wave drift")
    check([inventory(k) for k in keys]==[m for m,_ in read_json(OUT/"operators.json")],"Catalog drift")
    tables["a8"] = reference(OLD_PLAN)[2]["drift"]
    validators = {k:verifier(v) for k,v in tables.items()}
    s = Session()
    image = s.adopt(read_json(OUT/"image.json"))
    check(build(s)==image,"Planner changed")
    native = read_json(OUT/"native.json")
    calls = read_json(OUT/"calls.json")
    index,work = {},{}
    for j,(name,mode,pool,cur,avail,left,p,score,stats) in enumerate(calls):
        state = (name,mode,tuple(pool),cur,tuple(avail),left)
        check(state not in index,"Duplicate state")
        index[state] = j
        check(decide(s,tables[name],mode,pool,cur,avail,left)==(p,score,stats),"SI drift")
        result = validators[name](tuple(pool),cur,left,mode)
        check(result==(p,score,stats["eligible"],stats["expanded"],stats["depth"]),f"Decision drift {j}")
        check(native[f"row.p{j}"]==(p if isinstance(p,str) else f"p{p}"),"Native mismatch")
        if name!="a8":
            costs = work.setdefault(mode,Counter())
            costs.update(dict(states=1,selectorFuel=stats["fuel"],partitions=stats["partitions"],
                              deepStates=int(stats["depth"]==3),expanded=stats["expanded"]))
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
    for m,row in zip(PLAN["modes"],regression,strict=True):
        check(row[:4]==["a8",5,m,4],"Wrong A8 test")
        verify(row)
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
                                    ("abstain",int(row[5]=="abstain"))):
                            counts[k] = counts.get(k,0)+v
            best = groups[str(b)][name+".oracle"]
            check(exact(b)==(best["unique"],best["spent"]),"Not optimal")
            for t in range(54):
                for m in ("stop","cap8","cap48","three"):
                    a,c = results["two",t],results[m,t]
                    outcome = "same" if (a[5]=="unique")==(c[5]=="unique") else ("win" if c[5]=="unique" else "loss")
                    counts = pairs.setdefault(str(b),{}).setdefault(m,{})
                    counts[outcome] = counts.get(outcome,0)+1
                    if outcome!="same":
                        examples.setdefault(m+"-"+outcome,[a,c])
    check(next(stream,None) is None and used==set(range(len(calls))),"Coverage drift")
    files = [SOURCE,REL,OLD,FILTER,ANCESTOR,DEPTH,HERE/"wave_inversion.py",A8/"tapes.json",
             *sorted((HERE/"experiments/horizon").glob("*.py")),
             *sorted((HERE/"experiments/design").glob("*.py")),
             *sorted((HERE/"experiments/depth").glob("*.py")),
             *[OUT/n for n in ("seal.json","operators.json","tapes.json","image.json","calls.json",
                               "trials.json","native.json","regression.json")],
             *[OUT/f"h{j}.{ext}" for j in range(0,len(calls),300) for ext in ("rcl","rbc")]]
    return dict(status="PASS_BOUNDED",trials=len(trials),budgets=totals,byScenario=groups,
                paired=pairs,examples=examples,work={k:dict(v) for k,v in work.items()},
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in files})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A9 archive changed")
    print("PASS_BOUNDED A9")

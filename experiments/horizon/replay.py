"""Independent A8 verifier: rational stencil, direct target uniqueness and bitset DP."""
from collections import Counter
from itertools import product
from equation_cycle import integer
from experiments.design.replay import optimum, expected
from si.bridge import HERE,read_json,sha
from si.core import Session
from wave_inversion import independent_graphs, reference_matrix, multiply, inventory,check
from .selector import SOURCE, REL, OLD, FILTER, DESIGN, ANCESTOR, RULE, build, choose
from .runner import PLAN,OUT,PIN,OLD_PLAN,A7


def reference(plan):
    keys = sorted((edges,b,k) for edges,ring in independent_graphs("abcd")
                  for b in (["periodic"] if ring else ["free-end","zero-end"]) for k in (1,2))
    tapes = {}
    for w,(prev,cur) in plan["waves"].items():
        tapes[w] = []
        for key in keys:
            mat = reference_matrix("abcd",key)
            past,now = prev,cur
            row = []
            for _ in range(3):
                past,now = now,multiply(mat,now+past)
                row.extend(map(str,now))
            tapes[w].append(row)
    tables = {name:[[tapes[w][i][p] for w,p in product(waves,plan["slots"])] for i in range(54)]
              for name,waves in plan["scenarios"].items()}
    return keys,tapes,tables


def look(lines,pool,current,available,left,mode):
    if mode=="rate":
        return expected(lines,pool,current,available,left,"si"),None
    options = []
    splits = False
    for p in available:
        values = {lines[i][p] for i in pool}
        if len(values)<2:
            continue
        splits = True
        fee = 1 if current==p//4 else 3
        if fee>left:
            continue
        total = immediate = 0
        for v in values:
            group = [i for i in pool if lines[i][p]==v]
            if len(group)==1:
                total += 1
                immediate += 1
            elif mode=="two":
                scores = [0]
                for q in available:
                    if q!=p and fee+(1 if p//4==q//4 else 3)<=left:
                        scores.append(sum(n==1 for n in Counter(lines[i][q] for i in group).values()))
                total += max(scores)
        options.append((-total,-immediate,fee,p))
    if not options:
        return ("budget" if splits else "ambiguous"),None
    neg,initial,_,p = min(options)
    return p,(-neg,-initial)


def audit():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Bad seal")
    keys,tapes,tables = reference(PLAN)
    check(len(keys)==54 and tapes==read_json(OUT/"tapes.json"),"Wave drift")
    check([inventory(k) for k in keys]==[m for m,_ in read_json(OUT/"operators.json")],"Library drift")
    tables["a7"] = reference(OLD_PLAN)[2]["uniform"]
    s = Session()
    image = s.adopt(read_json(OUT/"image.json"))
    check(build(s)==image,"Changed planner")
    native = read_json(OUT/"native.json")
    calls = read_json(OUT/"calls.json")
    index,work = {},{}
    for j,(name,mode,pool,cur,avail,left,value,fuel,exp) in enumerate(calls):
        state = (name,mode,tuple(pool),cur,tuple(avail),left)
        check(state not in index,"Duplicate state")
        index[state] = j
        check(choose(s,tables[name],pool,cur,avail,left,mode)==(value,fuel,exp),"SI drift")
        p,scores = look(tables[name],pool,cur,avail,left,mode)
        if scores is not None:
            check(value[0]=="pick" and tuple(map(integer,value[2:]))==scores,"Wrong tree value")
        output = p if isinstance(p,str) else f"p{p}"
        check(output==native[f"row.p{j}"]==(value if isinstance(value,str) else value[1]),"Decision drift")
        if name!="a7":
            costs = work.setdefault(mode,Counter())
            costs.update(dict(states=1,selectorFuel=fuel,secondPartitions=exp))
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
                action = calls[key][6]
                check(action==p if end else action[1]==f"p{p}","Bad action")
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
        check(row[:4]==["a7",4,m,0],"Wrong A7 test")
        verify(row)
    stream = iter(read_json(OUT/"trials.json"))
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
                                    ("switches",(cost-len(row[4]))//2),("remaining",n)):
                            counts[k] = counts.get(k,0)+v
            best = groups[str(b)][name+".oracle"]
            check(exact(b)==(best["unique"],best["spent"]),"Not optimal")
            for t in range(54):
                a,c = results["one",t],results["two",t]
                kind = "same" if (a[5]=="unique")==(c[5]=="unique") else ("win" if c[5]=="unique" else "loss")
                counts = pairs.setdefault(str(b),{})
                counts[kind] = counts.get(kind,0)+1
                if kind!="same":
                    examples.setdefault(kind,[a,c])
    check(next(stream,None) is None and used==set(range(len(calls))),"Coverage drift")
    deltas = {b:dict(objective=r["one"]["unique"]-r["rate"]["unique"],
                     depth=r["two"]["unique"]-r["one"]["unique"],
                     gap=r["oracle"]["unique"]-r["two"]["unique"]) for b,r in totals.items()}
    files = [SOURCE,REL,OLD,FILTER,DESIGN,ANCESTOR,RULE,HERE/"wave_inversion.py",
             A7/"tapes.json",*sorted((HERE/"experiments/design").glob("*.py")),
             *sorted((HERE/"experiments/horizon").glob("*.py")),
             *[OUT/n for n in ("seal.json","operators.json","tapes.json","image.json","calls.json",
                               "trials.json","native.json","regression.json")],
             *[OUT/f"h{j}.{ext}" for j in range(0,len(calls),300) for ext in ("rcl","rbc")]]
    return dict(status="PASS_BOUNDED",trials=2592,budgets=totals,byScenario=groups,deltas=deltas,
                paired=pairs,examples=examples,work={k:dict(v) for k,v in work.items()},
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in files})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A8 report drift")
    print("PASS_BOUNDED A8")

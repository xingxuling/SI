"""Independent A7 audit: rational waves, exhaustive bit-set DP and event replay."""
from fractions import Fraction
from functools import cache
from itertools import permutations

from si.bridge import HERE, read_json, sha
from si.core import Session
from wave_inversion import check, inventory
from .seal import PLAN,OUT
from .runner import PIN
from .selector import build,select,DESIGN,RULE,OLD,FILTER,ANCESTOR


def reference():
    keys = set()
    for order in permutations("abcd"):
        for boundary in ("free-end","periodic","zero-end"):
            pairs = list(zip(order,order[1:]))
            if boundary=="periodic":
                pairs.append((order[-1],order[0]))
            for k in (1,2):
                keys.add((tuple(sorted(tuple(sorted(p)) for p in pairs)),boundary,k))
    data = {}
    for label,(prev,cur) in PLAN["waves"].items():
        data[label] = []
        for graph,boundary,k in sorted(keys):
            past,now = prev,cur
            line = []
            for _ in range(3):
                future = []
                for j,v in enumerate("abcd"):
                    adj = [i for i,u in enumerate("abcd") if tuple(sorted((v,u))) in graph]
                    delta = sum(now[i]-now[j] for i in adj)
                    if len(adj)==1 and boundary=="zero-end":
                        delta -= now[j]
                    future.append(2*now[j]-past[j]+Fraction(k,2)*delta)
                past,now = now,future
                line.extend(map(str,now))
            data[label].append(line)
    return sorted(keys),data


def optimum(lines):
    # No availability mask: any previously observed column is constant on this pool.
    partitions = []
    for col in zip(*lines):
        partitions.append([sum(1<<i for i,v in enumerate(col) if v==x) for x in set(col)])

    @cache
    def solve(mask,current,left):
        n = mask.bit_count()
        if n==1:
            return 1,0
        best = (0,0)
        for p,parts in enumerate(partitions):
            fee = 1 if current==p//4 else 3
            if fee>left:
                continue
            subsets = [m&mask for m in parts if m&mask]
            if len(subsets)==1:
                continue
            branches = [solve(m,p//4,left-fee) for m in subsets]
            best = max(best,(sum(v for v,_ in branches),sum(c for _,c in branches)-fee*n))
        return best

    def first(budget):
        leaves = [solve(m,0,budget-1) for m in partitions[0]]
        return sum(v for v,_ in leaves),len(lines)-sum(c for _,c in leaves)
    return first


def expected(lines,pool,current,available,left,mode):
    ranks = []
    for p in available:
        values = [lines[i][p] for i in pool]
        gain = len(pool)-max(values.count(v) for v in set(values))
        cost = 1 if p//4==current else 3
        if gain:
            ranks.append((-Fraction(gain,cost),cost,p))
    if mode=="si":
        if not ranks:
            return "ambiguous"
        feasible = [row for row in ranks if row[1]<=left]
        return min(feasible)[2] if feasible else "budget"
    local = [row for row in ranks if row[1]==1]
    if not local and mode=="fixed" and current==0:
        local = [row for row in ranks if row[2]//4==1]
    if not local:
        return "restricted"
    _,cost,p = min(local)
    return p if cost<=left else "budget"


def audit():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Broken A7 plan")
    keys,data = reference()
    check(len(keys)==54 and data==read_json(OUT/"tapes.json"),"Wave drift")
    check([inventory(k) for k in keys]==[m for m,_ in read_json(OUT/"operators.json")],"Model drift")
    s = Session()
    image = s.adopt(read_json(OUT/"image.json"))
    check(build(s)==image,"Selector drift")
    calls = read_json(OUT/"calls.json")
    native = read_json(OUT/"native.json")
    tables = {name:[[data[w][i][p] for w in names for p in PLAN["slots"]] for i in range(54)]
              for name,names in PLAN["scenarios"].items()}
    index = {}
    for i,(name,pool,cur,free,left,value,fuel) in enumerate(calls):
        key = (name,tuple(pool),cur,tuple(free),left)
        check(key not in index,"Duplicate cache state")
        index[key] = i
        check(select(s,tables[name],pool,free,cur,left)==(value,fuel),"SI execution drift")
        text = value if isinstance(value,str) else "-".join(value)
        check(native[f"row.p{i}"]==text,"Native receipt mismatch")
    trials = read_json(OUT/"trials.json")
    stream = iter(trials)
    budgets,groups,used,choices = {},{},[],{}
    for name,lines in tables.items():
        exact = optimum(lines)
        for budget in PLAN["budgets"]:
            for mode in PLAN["modes"]:
                if mode=="oracle" and budget>6:
                    continue
                for target in range(54):
                    a,b,c,d,events,stop,stopref = next(stream)
                    check([a,b,c,d]==[name,budget,mode,target] and events,"Trial identity")
                    pool,free,left,cur = list(range(54)),list(range(12)),budget,0
                    switches = 0
                    for j in range(len(events)+1):
                        end = j==len(events)
                        p = stop if end else events[j][0]
                        ref = stopref if end else events[j][-1]
                        if len(pool)==1:
                            check(end and stop=="unique" and ref is None,"Wrong unique stop")
                            break
                        if not j:
                            check(p==0 and ref is None,"Wrong first probe")
                        elif mode=="oracle":
                            # A decision may depend only on the observed prefix.
                            prefix = (name,budget,tuple((x[0],x[1]) for x in events[:j]))
                            check(choices.setdefault(prefix,p)==p and (not end or p=="stop"),"Oracle leaked target")
                        else:
                            check(expected(lines,pool,cur,free,left,mode)==p,"Greedy choice mismatch")
                            if mode=="si":
                                check(ref==index[name,tuple(pool),cur,tuple(free),left],"Bad call reference")
                                used.append(ref)
                                action = p if end else ["read" if cur==p//4 else "switch",f"p{p}"]
                                check(action==calls[ref][5],"Wrong SI action")
                        if end:
                            break
                        check(p in free,"Repeated action")
                        free.remove(p)
                        switches += int(cur!=p//4)
                        cur = p//4
                        left = budget-(j+1)-2*switches
                        pool = [i for i in range(54) if all(lines[i][q]==lines[target][q] for q in range(12) if q not in free)]
                        check(left>=0 and events[j][1:4]==[lines[target][p],left,pool],"Cost or inverse drift")
                    for store,k in ((budgets,mode),(groups,name+"."+mode)):
                        row = store.setdefault(str(budget),{}).setdefault(k,{})
                        for metric,value in [("targets",1),("reads",len(events)),("switches",switches),
                                             ("spent",budget-left),("remaining",len(pool)),(stop,1)]:
                            row[metric] = row.get(metric,0)+value
                if mode=="oracle":
                    result = groups[str(budget)][name+".oracle"]
                    check(exact(budget)==(result.get("unique",0),result["spent"]),"Optimum disagreement")
    check(next(stream,None) is None and set(used)==set(range(len(calls))),"Coverage mismatch")
    files = [DESIGN,RULE,OLD,FILTER,ANCESTOR,HERE/"wave_inversion.py",HERE/"examples/wave-inversion.si",
             HERE/"examples/wave-inversion-runner.si",HERE/"examples/four-equations.si",
             *sorted((HERE/"experiments/design").glob("*.py")),
             *[OUT/n for n in ("seal.json","operators.json","tapes.json","image.json","calls.json",
             "trials.json","native.json","design.rcl","design.rbc")]]
    return dict(status="PASS_BOUNDED",trials=len(trials),budgets=budgets,byScenario=groups,
                gap={b:v["oracle"].get("unique",0)-v["si"].get("unique",0) for b,v in budgets.items() if "oracle" in v},
                selector=dict(requests=len(used),misses=len(calls),cachedFuel=sum(c[-1] for c in calls),
                              compileFuel=image["compileFuel"]),hashes={p.relative_to(HERE).as_posix():sha(p) for p in files})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A7 report drift")
    print("PASS_BOUNDED A7")

"""Reconstruct A6 waveforms, choices, stop certificates and full inverse sets."""
from fractions import Fraction
from itertools import permutations
from si.bridge import HERE, read_json, sha
from si.core import Session
from wave_inversion import check,inventory
from .seal import OUT,PLAN
from .selector import build,choose,RULE,OLD,ANCESTOR,FILTER
from .runner import PIN


def reference():
    keys = set()
    for order in permutations("abcd"):
        for boundary in ("free-end","periodic","zero-end"):
            pairs = list(zip(order,order[1:]))
            if boundary=="periodic":
                pairs.append((order[-1],order[0]))
            graph = tuple(sorted(tuple(sorted(p)) for p in pairs))
            for k in (1,2):
                keys.add((graph,boundary,k))
    data = {}
    for label,prev,cur,*_ in PLAN["test"]+[PLAN["rescue"]]:
        data[label] = []
        for graph,boundary,k in sorted(keys):
            past,now = prev,cur
            line = []
            for _ in range(3):
                future = []
                for j,v in enumerate("abcd"):
                    adjacent = [i for i,u in enumerate("abcd") if tuple(sorted((v,u))) in graph]
                    delta = sum(now[i]-now[j] for i in adjacent)
                    if boundary=="zero-end" and len(adjacent)==1:
                        delta -= now[j]
                    future.append(2*now[j]-past[j]+Fraction(k,2)*delta)
                past,now = now,future
                line.extend(map(str,now))
            data[label].append(line)
    return sorted(keys),data


def audit():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"A6 protocol changed")
    keys,data = reference()
    operators = read_json(OUT/"operators.json")
    check([inventory(k) for k in keys]==[m for m,_ in operators] and len(keys)==54,"Catalog drift")
    check(data==read_json(OUT/"tapes.json"),"Nonzero waveform residual")
    s = Session()
    image = s.adopt(read_json(OUT/"image.json"))
    check(build(s)==image,"SI policy drift")
    calls = read_json(OUT/"calls.json")
    native = read_json(OUT/"native.json")
    lookup = {}
    for i,(label,pool,available,p,worst,fuel) in enumerate(calls):
        state = (label,tuple(pool),tuple(available))
        check(state not in lookup,"Repeated cache entry")
        lookup[state] = i
        check(choose(s,data[label],pool,available)==[p,worst,fuel],"SI call drift")
        check(native[f"row.p{i}"]==("ambiguous" if p is None else f"p{p}"),"Native mismatch")

    used = []
    def verify(label,target,initial,mode,first,events,stop):
        lines = data[label]
        pool = list(initial)
        available = list(range(12))
        path = []
        while available and len(pool)>1:
            ref = None
            if not path and first is not None:
                p = first
            elif mode=="late":
                p = next(j for j in [8,9,10,11,*range(8)] if j in available)
            else:
                def score(j):
                    column = [lines[i][j] for i in pool]
                    return max(column.count(v) for v in set(column))
                worst,p = min((score(j),j) for j in available)
                if worst==len(pool):
                    p = None
                if mode=="si":
                    ref = lookup[label,tuple(pool),tuple(available)]
                    used.append(ref)
                    check(calls[ref][3:5]==[p,worst],"Minimax disagreement")
                if p is None:
                    check(stop==ref,"Missing ambiguity certificate")
                    break
            available.remove(p)
            measured = set(range(12))-set(available)
            pool = [i for i in initial if all(lines[i][q]==lines[target][q] for q in measured)]
            path.append([p,lines[target][p],pool,ref])
        else:
            check(stop is None,"Spurious stop")
        check(events==path and target in pool,"Inverse set or trace mismatch")
        if len(pool)>1:
            check(all(lines[i]==lines[target] for i in pool),"Premature ambiguity")
        return pool

    def add(row,events,pool):
        for k,v in (("cases",1),("unique",int(len(pool)==1)),("ambiguous",int(len(pool)>1)),
                    ("measurements",len(events)),("candidates",len(pool))):
            row[k] = row.get(k,0)+v
        row["worstRemaining"] = max(row.get("worstRemaining",0),len(pool))

    budgets,groups,extra = {},{},{}
    traces = iter(read_json(OUT/"traces.json"))
    rescues = iter(read_json(OUT/"extra.json"))
    initial = list(range(54))
    for label,_,_,first in PLAN["test"]:
        for target in initial:
            for mode in PLAN["modes"]:
                a,b,c,events,stop = next(traces)
                check((a,b,c)==(label,target,mode),"Trial order drift")
                pool = verify(label,target,initial,mode,first,events,stop)
                for budget in PLAN["budgets"]:
                    prefix = events[:budget]
                    for store,key in ((budgets,mode),(groups,label+"."+mode)):
                        row = store.setdefault(str(budget),{}).setdefault(key,{})
                        add(row,prefix,prefix[-1][2])
                if mode=="si" and len(pool)>1:
                    a,b,path,end = next(rescues)
                    check((a,b)==(label,target),"Extra excitation mismatch")
                    final = verify(PLAN["rescue"][0],target,pool,mode,None,path,end)
                    add(extra,path,final)
    check(next(traces,None) is None and next(rescues,None) is None,"Extra cases")
    check(set(used)==set(range(len(calls))),"Unreachable cached choice")
    check(all(m["si"]==m["python"] for m in budgets.values()),"Controller disagreement")
    files = [RULE,OLD,ANCESTOR,FILTER,HERE/"wave_inversion.py",HERE/"examples/wave-inversion.si",
             HERE/"examples/wave-inversion-runner.si",HERE/"examples/four-equations.si",
             *sorted((HERE/"experiments/dynamic").glob("*.py")),
             *[OUT/n for n in ("seal.json","operators.json","tapes.json","image.json","calls.json",
             "traces.json","extra.json","native.json","dynamic.rcl","dynamic.rbc")]]
    return dict(status="PASS_BOUNDED",budgets=budgets,byWave=groups,extra=extra,truthRetained=True,
                exactInverseSets=True,selector=dict(requests=len(used),misses=len(calls),
                cachedFuel=sum(c[-1] for c in calls),uncachedFuel=sum(calls[i][-1] for i in used),
                compileFuel=image["compileFuel"]),hashes={p.relative_to(HERE).as_posix():sha(p) for p in files})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A6 archive mismatch")
    print("PASS_BOUNDED A6")

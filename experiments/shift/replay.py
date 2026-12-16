"""Check sealed A3 cohorts, all observed prefixes and SI decisions offline."""
from itertools import combinations
from functools import cache

from ai_review import check
from si.bridge import HERE, read_json, sha
from si.core import Session
from wave_inversion import reference_matrix
from .split import OUT, PROBES, E, N, manifest
from .runner import PIN, SOURCE


@cache
def signature(bits, factor):
    edges = [edge for edge, flag in zip(E,bits) if flag == "1"]
    matrix = reference_matrix(list(N), (edges, "free-end", factor))
    return tuple("r"+str(int(2*matrix[i][j])) for i,j in PROBES)


def coverage(samples, split):
    groups = ("known","development","validation","test")
    owners = {f:g for g in groups for f in split[g]}
    check(len(owners) == 21 and [len(split[g]) for g in groups] == [2,5,4,10], "Split overlap")
    # Independent closure under adjacent transpositions generates all relabelings.
    labels = {}
    for root, group in owners.items():
        todo = [root]
        family = set()
        while todo:
            bits = todo.pop()
            if bits in family:
                continue
            family.add(bits)
            for i in range(4):
                switch = {i:i+1,i+1:i}
                todo.append("".join(bits[E.index(tuple(sorted((switch.get(a,a), switch.get(b,b)))))]
                                    for a,b in E))
        for b in family:
            check(b not in labels, "Isomorphic split leak")
            labels[b] = (group,root)
    expected = set()
    for b,(g,f) in labels.items():
        expected.add((g,f,b,1,None))
        if g == "known":
            expected.add(("parameters",f,b,2,None))
            expected.update(("corruption",f,b,1,i) for i in range(15))
    check(len(labels) == 728 and len(samples) == len(expected) == 1880
          and set(map(tuple,samples)) == expected, "Incomplete domain")
    return {b:signature(b,1) for b,(g,_) in labels.items() if g=="known"}


@cache
def varying(i, degree, measured):
    # Enumerate all neighbor sets instead of using the SI residual equality test.
    possible = [set(row) for row in combinations([j for j in range(5,15) if i in PROBES[j]],degree)
                if all((p in row) == yes for p,yes in measured)]
    check(bool(possible), "Invalid compatible prefix")
    return set.union(*possible) - set.intersection(*possible)


def oracle(data, mode, catalog):
    order = []
    pool = set(catalog)
    seq = range(5,15) if mode=="edges" else range(15)
    while pool and len(order)<len(seq):
        if mode=="singleton" and len(pool)==1:
            break
        if mode=="degree" and len(order)>=5:
            options = [varying(i,4-int(data[i][1]),tuple((p,data[p]=="r1") for p in order[5:]
                                                       if i in PROBES[p])) for i in N]
            p = next((j for j,(a,b) in enumerate(E,5) if j in options[a] & options[b]),None)
            if p is None:
                break
        else:
            p = seq[len(order)]
        order.append(p)
        pool = {b for b in pool if catalog[b][p]==data[p]}
    check(len(pool)<=1, "Ambiguous terminal")
    return order, next(iter(pool),None)


def audit():
    split = read_json(OUT/"split.json")
    check(sha(OUT/"split.json")==PIN and split==manifest(), "Seal broken")
    samples = read_json(OUT/"samples.json")
    catalog = coverage(samples,split)
    session = Session()
    image = session.adopt(read_json(OUT/"image.json"))
    check(image == session.build(SOURCE.read_text(encoding="utf-8")), "Image drift")
    state = read_json(OUT/"native.json")
    for s in range(1,5):
        for r in range(s+1):
            check(state[f"row.p{r}{s}"] == ("open" if 0<r<s else "fixed"), "Native drift")
    calls = read_json(OUT/"calls.json")
    for args, decision, fuel in calls:
        receipt = session.run([args])
        check((receipt["value"],receipt["primitiveFuel"])==(decision,fuel), "Selector drift")
    trials = iter(read_json(OUT/"traces.json"))
    budgets, families, failures, missed = {}, {}, {}, {}
    for i,(group,family,bits,k,changed) in enumerate(samples):
        data = list(signature(bits,k))
        if changed is not None:
            data[changed] = "r"+str((int(data[changed][1])+1)%4)
        for mode in split["policies"]:
            order, name = oracle(data,mode,catalog)
            for budget in split["budgets"]:
                cost = min(budget,len(order))
                events = [[j,data[j]] for j in order[:budget]]
                value = name
                if budget<len(order):
                    events.append([order[budget],None])
                    value, status = None,"budget_exhausted"
                else:
                    status = "identified" if value else "unknown"
                trial = next(trials)
                check(trial == [i,mode,budget,status,value,events,cost], f"Trace mismatch {trial}")
                score = status
                if value:
                    score = "correct" if catalog[value]==tuple(data) else "false_accept"
                    if score=="false_accept":
                        failures.setdefault(mode+"."+group,trial)
                        if group=="corruption" and budget==15:
                            counts = missed.setdefault(mode, {"read":0, "unread":0})
                            counts["read" if changed in order else "unread"] += 1
                for store,key in ((budgets,group),(families,group+"."+family)):
                    row = store.setdefault(str(budget),{}).setdefault(mode,{}).setdefault(key,{})
                    for metric,n in (("count",1),("measurements",cost),(score,1)):
                        row[metric] = row.get(metric,0)+n
    check(next(trials,None) is None, "Unexpected extra trial")
    for mode in split["policies"]:
        check(budgets["15"][mode]["known"].get("correct")==72,"Known regression")
    for mode in ("degree","strict"):
        for g in ("development","validation","test","parameters"):
            check(budgets["15"][mode][g].get("unknown")==budgets["15"][mode][g]["count"],
                  "Unjustified acceptance")
    check(budgets["15"]["strict"]["corruption"].get("unknown")==1080,"Strict mismatch")
    files = [SOURCE, *sorted((HERE/"experiments/shift").glob("*.py")), HERE/"experiments/online/provider.py",
             HERE/"wave_inversion.py", *[OUT/f for f in ("image.json","native.json","degree.rcl",
             "degree.rbc","split.json","samples.json","calls.json","traces.json")]]
    return dict(status="PASS_BOUNDED", trials=len(samples)*16, budgets=budgets, families=families,
                corruptionFalseAcceptAt15=missed,
                firstFailures=failures, uniqueCalls=len(calls), selectorFuel=sum(c[2] for c in calls),
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in files})


if __name__ == "__main__":
    check(audit()==read_json(OUT/"report.json"),"Report mismatch")
    print("PASS_BOUNDED A3")

"""A4 independent scoring with rational signatures and neighbor-set enumeration."""
from collections import Counter
from functools import cache
from itertools import combinations

from si.bridge import HERE, sha, read_json
from si.core import Session
from wave_inversion import reference_matrix
from .seal import P, E, OUT, manifest
from .learn import A3, SOURCE, PIN, PROBES, check, generate


@cache
def possibilities(n, i, degree, evidence):
    edges = P if n==6 else PROBES
    slots = [j for j in range(n,len(edges)) if i in edges[j]]
    rows = [set(row) for row in combinations(slots,degree)
            if all((j in row)==flag for j,flag in evidence)]
    check(bool(rows),"Inconsistent reference")
    return set.union(*rows),set.intersection(*rows)


def tags(n, history):
    edges = P if n==6 else PROBES
    seen = dict(history)
    result = {}
    for i in range(n):
        obs = tuple((j,v=="r1") for j,v in history if j>=n and i in edges[j])
        some, all_rows = possibilities(n,i,4-int(seen[i][1]),obs)
        for j in range(n,len(edges)):
            if j not in seen and i in edges[j]:
                result.setdefault(j,[]).append("full" if j in all_rows else "open" if j in some else "empty")
    return {j:"-".join(sorted(v)) for j,v in result.items()}


def inputs():
    samples = read_json(A3/"samples.json")
    for i,m,b,status,_,events,_ in read_json(A3/"traces.json"):
        if m=="degree" and b==15 and samples[i][0]=="corruption" and status=="identified":
            yield [i,tags(5,events)[samples[i][-1]]]


@cache
def signature(bits):
    matrix = reference_matrix(range(6),([e for e,x in zip(E,bits) if x=="1"],"free-end",1))
    return tuple("r"+str(int(2*matrix[a][b])) for a,b in P)


def oracle(mode, data, catalog, winner):
    pool = set(catalog)
    events = []
    pending = None
    while pool and len(events)<21:
        if mode=="strict" or len(events)<6:
            j = len(events)
        else:
            if pending is None:
                classes = tags(6,events)
                pending = [j for j,k in classes.items() if k=="open-open"][:1]
                if pending:
                    j = pending[0]
                    pending = None
                else:
                    pending = [j for j,k in classes.items() if k==winner]
                    if mode=="parent":
                        pending = []
                    if mode=="equal_cost":
                        pending = list(classes)[:len(pending)]
                    if not pending:
                        break
                    j = pending.pop(0)
            elif pending:
                j = pending.pop(0)
            else:
                break
        events.append([j,data[j]])
        pool = {b for b in pool if catalog[b][j]==data[j]}
    check(len(pool)<=1,"Multiple compatible models")
    return events,next(iter(pool),None)


def audit():
    seal = read_json(OUT/"seal.json")
    check(sha(OUT/"seal.json")==PIN and seal==manifest(),"Seal mismatch")
    records = list(inputs())
    check(records==read_json(OUT/"training.json"),"Training extraction mismatch")
    counts = Counter(k for _,k in records)
    winner = max(seal["ties"],key=counts.__getitem__)
    session = Session()
    child = generate(session,records,seal["ties"])
    check(child==read_json(OUT/"child.json"),"Regeneration drift")
    native = read_json(OUT/"native.json")
    for i,key in enumerate(seal["ties"]):
        check(session.run([key],"revisit")["value"]==native[f"row.p{i}"]==
              ("measure" if key==winner else "skip"),"Wrong learned class")
    check(session.rollback()==read_json(A3/"image.json"),"Wrong rollback image")
    check(sha(OUT/"parent.json")==sha(OUT/"restored.json"),"Rollback mismatch")
    catalog = {b:signature(b) for f in ("path","cycle") for b in seal["families"][f]}
    budgets, families, first = {}, {}, {}
    paired, examples = Counter(), {}
    for file, modes in [("parent",["parent"]),("competition",["child","strict","equal_cost"])]:
        trials = iter(read_json(OUT/f"{file}.json"))
        for f in ("path","cycle","fork"):
            for bits in seal["families"][f]:
                for fault in ([None] if f=="fork" else [None,*range(21)]):
                    data = list(signature(bits))
                    if fault is not None:
                        data[fault] = f"r{(int(data[fault][1])+1)%4}"
                    group = "fault" if fault is not None else "fork" if f=="fork" else "known"
                    child_at_limit = None
                    for mode in modes:
                        full, name = oracle(mode,data,catalog,winner)
                        for budget in seal["budgets"]:
                            events = full[:budget]
                            value = name
                            if len(full)>budget:
                                events.append([full[budget][0],None])
                                status,value = "budget_exhausted",None
                            else:
                                status = "identified" if name else "unknown"
                            trial = next(trials)
                            check(trial==[f,bits,fault,mode,budget,status,value,events],f"Mismatch {trial}")
                            if budget==21 and mode=="child":
                                child_at_limit = trial
                            if budget==21 and mode=="equal_cost":
                                if group=="known":
                                    check(len(child_at_limit[-1])==len(events),"Unpaired cost")
                                if group=="fault":
                                    result = "same"
                                    if child_at_limit[5]!=status:
                                        result = "childOnlyDetected" if status=="identified" else "controlOnlyDetected"
                                        examples.setdefault(result,[child_at_limit,trial])
                                    paired[result] += 1
                            outcome = status
                            if value:
                                outcome = "correct" if catalog[value]==tuple(data) else "false_accept"
                            if outcome=="false_accept":
                                first.setdefault(mode,trial)
                            for store,label in [(budgets,group),(families,f+"."+group)]:
                                row = store.setdefault(str(budget),{}).setdefault(mode,{}).setdefault(label,{})
                                row[outcome] = row.get(outcome,0)+1
                                row["measurements"] = row.get("measurements",0)+min(len(full),budget)
        check(next(trials,None) is None,"Extra trial")
    top = budgets["21"]
    for mode in top:
        check(top[mode]["known"].get("correct")==120 and top[mode]["fork"].get("unknown")==60,
              "Invalid clean or fork result")
    check(top["strict"]["fault"]["unknown"]==2520 and
          top["child"]["fault"].get("false_accept",0)<top["parent"]["fault"]["false_accept"]
          and top["child"]["known"]["measurements"]==top["equal_cost"]["known"]["measurements"],
          "A4 gate failed")
    files = [SOURCE,HERE/"wave_inversion.py",HERE/"experiments/online/provider.py",
             *sorted((HERE/"experiments/regenerate").glob("*.py")),
             *[A3/n for n in ("image.json","samples.json","traces.json","report.json")],
             *[OUT/n for n in ("seal.json","training.json","child.json","child.rcl","child.rbc",
                               "native.json","parent.json","competition.json","restored.json")]]
    return dict(status="PASS_BOUNDED", trials=21600, rollbackTrials=5400, parent=child["parent"],
                child=child["imageRoot"], generator=child["origin"]["generator"], counts=dict(counts),
                winner=winner,budgets=budgets,families=families,firstFailures=first,
                pairedFaultsAt21=dict(paired), pairedExamples=examples,
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in files})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A4 archive mismatch")
    print("PASS_BOUNDED A4")

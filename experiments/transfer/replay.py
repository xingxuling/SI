"""Offline A5 differential: independent graph recurrence and exhaustive inverse sets."""
from collections import Counter
from fractions import Fraction
from itertools import permutations

from si.bridge import HERE, read_json, sha
from si.core import Session
from .runner import GENERATOR, POLICY, PIN, check, learn
from .seal import PLAN, OUT


def reference():
    keys = set()
    for order in permutations("abcd"):
        for boundary in ("free-end","zero-end","periodic"):
            pairs = list(zip(order,order[1:]))
            if boundary=="periodic":
                pairs.append((order[-1],order[0]))
            for scale in (1,2):
                keys.add((tuple(sorted(tuple(sorted(p)) for p in pairs)),boundary,scale))
    operators = sorted(keys)
    data = {}
    for label,prev,cur,_ in PLAN["train"]+PLAN["test"]:
        data[label] = []
        for edges,boundary,scale in operators:
            neighbors = [[j for j,b in enumerate("abcd") if tuple(sorted((a,b))) in edges]
                         for a in "abcd"]
            past,now = prev,cur
            line = []
            for _ in range(3):
                future = []
                for i,adj in enumerate(neighbors):
                    lap = sum(now[j]-now[i] for j in adj)
                    if boundary=="zero-end" and len(adj)==1:
                        lap -= now[i]
                    future.append(2*now[i]-past[i]+Fraction(scale,2)*lap)
                line.extend(future)
                past,now = now,future
            data[label].append(line)
    return operators,data


def votes_for(keys, data):
    votes = []
    for label,_,_,first in PLAN["train"]:
        for target,(_,boundary,_) in enumerate(keys):
            if boundary=="periodic":
                continue
            lines = [x for x in data[label] if x[first]==data[label][target][first]]
            if len(lines)>1:
                costs = [min(sum(a[p]==b[p] for a in lines for b in lines)
                             for p in range(start,start+4)) for start in (4,8)]
                votes.append([label,target,costs,"t2" if costs[0]<=costs[1] else "t3"])
    return votes


def trace(lines, target, first, mode, winner):
    priority = {"child":int(winner[1]),"late":3}.get(mode)
    positions = [first]+[p for p in range(12) if p!=first]
    if priority:
        positions = [first]+[p for p in positions[1:] if p//4+1==priority]+[
            p for p in positions[1:] if p//4+1!=priority]
    pool = list(range(len(lines)))
    events, used = [], []
    while positions and len(pool)>1:
        if used and mode=="minimax":
            def worst(p):
                readings = [lines[i][p] for i in pool]
                return max(readings.count(v) for v in set(readings))
            p = min(positions,key=worst)
        else:
            p = positions[0]
        used.append(p)
        positions.remove(p)
        pool = [i for i,line in enumerate(lines) if all(line[j]==lines[target][j] for j in used)]
        events.append([p,str(lines[target][p]),pool])
    return events


def audit():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Plan drift")
    keys, data = reference()
    inventory = read_json(OUT/"operators.json")
    check(len(keys)==len(inventory)==54,"Incomplete operator library")
    for (model,root),(edges,boundary,k) in zip(inventory,keys):
        check(model==dict(edges=list(map(list,edges)),boundary=boundary,twiceCourantSquared=k)
              and len(root)==64,"Wrong operator order")
    tapes = read_json(OUT/"tapes.json")
    check(tapes=={k:[list(map(str,x)) for x in v] for k,v in data.items()},"Waveform drift")
    votes = votes_for(keys,data)
    check(votes==read_json(OUT/"votes.json"),"Training mismatch")
    counts = Counter(v[3] for v in votes)
    winner = max(PLAN["keys"],key=counts.__getitem__)
    s = Session()
    parent = s.adopt(read_json(OUT/"parent.json"))
    check(parent==s.build(POLICY.read_text(encoding="utf-8")),"Parent mismatch")
    _,child = learn(s,parent,inventory,{k:tapes[k] for k,*_ in PLAN["train"]})
    check(child==read_json(OUT/"child.json") and child["parent"]==parent["imageRoot"],"Child drift")
    states = read_json(OUT/"native.json")
    for key in PLAN["keys"]:
        check(s.run([key],"revisit")["value"]==states["row."+key]==
              ("measure" if key==winner else "skip"),"Native selector mismatch")
    check(s.rollback()==parent and sha(OUT/"before.json")==sha(OUT/"restored.json"),"Rollback mismatch")
    summaries,groups,seen = {},{},set()
    starts = {label:p for label,_,_,p in PLAN["test"]}
    for label,target,mode,events in read_json(OUT/"before.json")+read_json(OUT/"trials.json"):
        key = label,target,mode
        check(key not in seen and mode in PLAN["modes"] and 0<=target<54,"Invalid trial")
        seen.add(key)
        lines = data[label]
        check(events==trace(lines,target,starts[label],mode,winner),f"First divergence {key}")
        for b in PLAN["budgets"]:
            path = events[:b]
            positions = {p for p,_,_ in path}
            pool = path[-1][2]
            check(target in pool,"Truth lost")
            residual = max(abs(lines[i][p]-lines[target][p]) for i in pool for p in positions)
            check(residual==0,"Nonzero measured residual")
            unseen = max((abs(lines[i][p]-lines[target][p]) for i in pool
                          for p in range(12) if p not in positions),default=Fraction(0))
            for store,group in ((summaries,mode),(groups,mode+"."+label+"."+keys[target][1])):
                row = store.setdefault(str(b),{}).setdefault(group,{})
                for metric,n in [("retained",1),("unique",int(len(pool)==1)),
                                 ("ambiguous",int(len(pool)>1)),("candidates",len(pool)),
                                 ("measurements",len(path)),("measuredResidual",0)]:
                    row[metric] = row.get(metric,0)+n
                row["maxUnseenResidual"] = str(max(Fraction(row.get("maxUnseenResidual",0)),unseen))
    check(len(seen)==648,"Incomplete tests")
    parent_rows = read_json(OUT/"before.json")
    candidates = read_json(OUT/"trials.json")
    changed = sum(a[3]!=b[3] for a,b in zip(parent_rows,candidates[::3],strict=True))
    check(changed>0 and all(r["retained"]==162 for r in summaries["12"].values()),"No transfer")
    files = [POLICY,GENERATOR,HERE/"wave_inversion.py",HERE/"examples/wave-inversion.si",
             HERE/"examples/wave-inversion-runner.si",*sorted((HERE/"experiments/transfer").glob("*.py")),
             *[OUT/f for f in ("seal.json","operators.json","tapes.json","parent.json","child.json",
             "votes.json","before.json","trials.json","restored.json","frame.rcl","frame.rbc","native.json")]]
    return dict(status="PASS_BOUNDED", votes=dict(counts),winner=winner,budgets=summaries,
                byWaveAndBoundary=groups,changedPaths=changed,rollbackPaths=len(parent_rows),
                parent=parent["imageRoot"],child=child["imageRoot"],generator=child["origin"]["generator"],
                hashes={p.relative_to(HERE).as_posix():sha(p) for p in files})


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A5 report mismatch")
    print("PASS_BOUNDED A5")

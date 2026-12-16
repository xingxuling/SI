"""A14 blind dispatch with paired, order-balanced wall times."""
from time import perf_counter_ns as clock
import sys
import subprocess
from si.bridge import write_json,root
from wave_inversion import check
from experiments.horizon.replay import reference
from .selector import ENGINES,learn,route,old,resume
from .seal import PLAN,OUT


def inputs():
    for name,lines in reference(PLAN)[2].items():
        for prefix in PLAN["prefixes"]:
            groups = {}
            for i,row in enumerate(lines):
                groups.setdefault(tuple(row[p] for p in prefix),[]).append(i)
            free = [q for q in range(12) if q not in prefix]
            for pool in groups.values():
                if len(pool)>1:
                    for left in PLAN["remaining"]:
                        yield name,(lines,pool,prefix[-1]//4,free,left)


def measure(mode,sessions,policy,args):
    tick = clock()
    if mode=="auto":
        label = route(policy,args[1],args[4])
        dispatch = clock()-tick
    else:
        label,dispatch = mode,0
    module,s = ENGINES[label],sessions[label]
    s.counts.clear()
    start = module.begin(s,*args)
    final = module.advance(s,start,PLAN["cap"],start["contextRoot"])
    a,v,stats = module.summarize(final)
    elapsed = clock()-tick
    cost = dict(calls=dict(s.counts),fuel=stats.pop("fuel"))
    return [a,v,stats],cost,elapsed,dispatch,label,start


def run():
    from .replay import audit
    tick = clock()
    policy = learn()
    setup = dict(policy=clock()-tick)
    sessions = {}
    for label,module in ENGINES.items():
        tick = clock()
        sessions[label] = old.planner(module)
        setup[label] = clock()-tick
    cases = list(inputs())
    rows,saved = [],{}
    for name,args in cases:
        row = dict(name=name,metrics={},ns={m:[] for m in PLAN["orders"][0]},dispatch=[])
        for m in ("full","batch","auto"):
            result,cost,_,_,label,start = measure(m,sessions,policy,args)
            check(row.setdefault("result",result)==result,"Warm decision mismatch")
            row["metrics"][m] = cost
        row["route"] = label
        if result[2]["expanded"]>8:
            key = start["contextRoot"]
            saved[key] = resume(sessions,policy,start,key,8)
        rows.append(row)
    check(saved,"No pending states")
    write_json(OUT/"saved.json",saved)
    subprocess.run([sys.executable,"-B","-m","experiments.routing.resume",str(OUT/"saved.json"),
                    str(OUT/"resumed.json"),root("a14-bundle",saved),"40"],check=True)
    for order in PLAN["orders"]:
        for i,(_,args) in enumerate(cases):
            row = rows[i]
            j = i%3
            for m in order[j:]+order[:j]:
                result,cost,ns,dispatch,label,_ = measure(m,sessions,policy,args)
                check(result==row["result"] and cost==row["metrics"][m],"Timed decision mismatch")
                row["ns"][m].append(ns)
                if m=="auto":
                    check(label==row["route"],"Unstable route")
                    row["dispatch"].append(dispatch)
    write_json(OUT/"measurements.json",dict(policy=policy,setupNs=setup,rows=rows))
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["total"])

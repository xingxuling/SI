"""A15 blind dispatch with paired, order-balanced wall times."""
from time import perf_counter_ns as clock
import sys
import subprocess
from si.bridge import write_json,root
from wave_inversion import check
from experiments.horizon.replay import reference
from .selector import ENGINES,learn,launch,old,resume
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
    if mode in ("batch","full"):
        label = mode
        s = sessions[label]
        s.counts.clear()
        start = ENGINES[label].begin(s,*args)
        grouped = dispatch = 0
        structure = None
    else:
        label,start,structure,grouped,dispatch = launch(sessions,policy,args,mode=="auto")
    module,s = ENGINES[label],sessions[label]
    final = module.advance(s,start,PLAN["cap"],start["contextRoot"])
    a,v,stats = module.summarize(final)
    elapsed = clock()-tick
    cost = dict(calls=dict(s.counts),fuel=stats.pop("fuel"))
    return [a,v,stats],cost,elapsed,dispatch,label,start,structure,grouped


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
    rows = []
    saved = {1:{},8:{}}
    for name,args in cases:
        row = dict(name=name,metrics={},ns={m:[] for m in PLAN["orders"][0]},dispatch=[],grouping=[])
        for m in ("full","batch","shared","auto"):
            result,cost,_,_,label,start,structure,_ = measure(m,sessions,policy,args)
            check(row.setdefault("result",result)==result,"Warm decision mismatch")
            row["metrics"][m] = cost
        row.update(route=label,structure=structure)
        for limit,bundle in saved.items():
            if result[2]["expanded"]>limit:
                key = start["contextRoot"]
                bundle[key] = resume(sessions,policy,start,key,limit)
        rows.append(row)
    check(saved[1],"No pending states")
    for limit,bundle in saved.items():
        write_json(OUT/f"saved{limit}.json",bundle)
        subprocess.run([sys.executable,"-B","-m","experiments.workload.resume",str(OUT/f"saved{limit}.json"),
                        str(OUT/f"resumed{limit}.json"),root("a15-bundle",bundle),str(48-limit)],check=True)
    for order in PLAN["orders"]:
        for i,(_,args) in enumerate(cases):
            row = rows[i]
            j = i%3
            for m in order[j:]+order[:j]:
                result,cost,ns,dispatch,label,_,structure,grouped = measure(m,sessions,policy,args)
                check(result==row["result"] and cost==row["metrics"][m],"Timed decision mismatch")
                row["ns"][m].append(ns)
                if m=="auto":
                    check(label==row["route"],"Unstable route")
                    check(row["structure"]==structure,"Workload drift")
                    row["dispatch"].append(dispatch)
                    row["grouping"].append(grouped)
    write_json(OUT/"measurements.json",dict(policy=policy,setupNs=setup,rows=rows))
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["total"])

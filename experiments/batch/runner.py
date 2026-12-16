"""Paired wall-time benchmark, A11 vs A13. A12 is a call-count control."""
from collections import Counter
from time import perf_counter_ns
import subprocess
import sys

from si.bridge import read_json, write_json, sha, root
from si.core import Session
from wave_inversion import check
from experiments.horizon.replay import reference
from experiments.incremental.seal import OUT as OLD, PLAN as OLD_PLAN
from experiments.incremental import selector as delta
from experiments.revalue import selector as full
from . import selector as batch
from .seal import OUT, PLAN

PIN = "db17d2f7e6a08a0a1220342f3093eb13ac9c7f26331182bb2fbe936500bd9556"


def inputs():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Protocol drift")
    old = reference(OLD_PLAN)[2]
    for n,m,pool,cur,free,left,*_ in read_json(OLD/"calls.json"):
        if m=="live48" and n in old:
            yield n,(old[n],pool,cur,free,left)
    for n,lines in reference(PLAN)[2].items():
        for b in PLAN["budgets"]:
            for v in sorted({row[0] for row in lines}):
                pool = [i for i,row in enumerate(lines) if row[0]==v]
                if len(pool)>1:
                    yield n,(lines,pool,0,list(range(1,12)),b-1)


class Meter(Session):
    def run(self,args,entry=None,fuel=100000):
        self.counts[entry] += 1
        return super().run(args,entry,fuel)


def planner(module):
    s = Meter()
    s.counts = Counter()
    module.build(s)
    return s


def measure(module,s,args):
    s.counts.clear()
    tick = perf_counter_ns()
    initial = module.begin(s,*args)
    final = module.advance(s,initial,PLAN["cap"],initial["contextRoot"])
    a,v,stats = module.summarize(final)
    elapsed = perf_counter_ns()-tick
    fuel = stats.pop("fuel")
    for key in ("updates","duels"):
        stats.pop(key,None)
    return [a,v,stats],dict(calls=dict(s.counts),fuel=fuel),elapsed,initial


def run():
    from .replay import audit
    cases = list(inputs())
    modules = dict(full=full,batch=batch,delta=delta)
    sessions = {k:planner(m) for k,m in modules.items()}
    rows,saved = [],{}
    # All three implementations process every state once before timed passes.
    for name,args in cases:
        row = dict(name=name,metrics={},ns=dict(full=[],batch=[]))
        for k,m in modules.items():
            result,cost,_,initial = measure(m,sessions[k],args)
            check(row.setdefault("result",result)==result,"Warmup divergence")
            row["metrics"][k] = cost
            if k=="batch":
                row["actions"] = len(initial["actions"])
                if result[2]["expanded"]>=8:
                    key = initial["contextRoot"]
                    snap = batch.advance(sessions[k],initial,8,key)
                    if snap["decision"][3] is not None:
                        saved[key] = snap
        rows.append(row)
    check(saved,"No pending work")
    write_json(OUT/"saved.json",saved)
    subprocess.run([sys.executable,"-B","-m","experiments.batch.resume",str(OUT/"saved.json"),
                    str(OUT/"resumed.json"),"--digest",root("a13-bundle",saved),"--extra","40"],check=True)
    for first in PLAN["orders"]:
        for i,(_,args) in enumerate(cases):
            order = ["full","batch"]
            if (first=="batch") ^ bool(i%2):
                order.reverse()
            for k in order:
                result,cost,ns,_ = measure(modules[k],sessions[k],args)
                row = rows[i]
                check(result==row["result"] and cost==row["metrics"][k],"Timed decision drift")
                row["ns"][k].append(ns)
    write_json(OUT/"measurements.json",rows)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["total"])

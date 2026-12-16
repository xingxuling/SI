"""Exploratory A12 paired timing. Keep the registered replay and fuel accounting unchanged."""
from pathlib import Path
from collections import Counter
from time import perf_counter_ns
from experiments.incremental.runner import Session, OUT, read_json, write_json, sha, build, decide, table, PLAN
from wave_inversion import check


class Meter:
    def __init__(self, session, shared=False):
        self.session = session
        self.current = session.current
        self.shared = shared
        self.cache = {}
        self.stats = Counter()

    def run(self, args, entry, **kwargs):
        # One fixed image, one bounded benchmark pass. Only score pairs may cross decisions.
        check(self.current is self.session.current,"Changed planner")
        key = None
        if self.shared and entry=="duel":
            key = (repr(args),kwargs["fuel"])
            if key in self.cache:
                self.stats["hits"] += 1
                return self.cache[key]
        start = perf_counter_ns()
        result = self.session.run(args,entry,**kwargs)
        self.stats[entry+"Ns"] += perf_counter_ns()-start
        self.stats[entry+"Calls"] += 1
        self.stats["executedFuel"] += result["primitiveFuel"]
        if key is not None:
            self.cache[key] = result
        return result


def measure():
    session = Session()
    build(session)
    calls = read_json(OUT/"calls.json")
    tapes = read_json(OUT/"tapes.json")
    tables = {n:table(PLAN,tapes,n) for n in PLAN["scenarios"]}
    results = []
    for reverse in (False,True):
        meters = {k:Meter(session,k=="shared") for k in ("live","delta","shared")}
        for n,m,pool,cur,free,left,p,v,work in calls:
            if n not in tables or m!="delta48":
                continue
            for label in (reversed(meters) if reverse else meters):
                meter = meters[label]
                tick = perf_counter_ns()
                mode = "live48" if label=="live" else m
                a,b,stats = decide(meter,tables[n],mode,pool,cur,free,left)
                meter.stats["elapsedNs"] += perf_counter_ns()-tick
                meter.stats["states"] += 1
                check((a,b)==(p,v) and all(stats[k]==x for k,x in work.items()
                      if k not in ("duels","updates","fuel")),"Profile path changed")
                if label!="live":
                    check(stats==work,"Logical work drift")
        results.append({k:dict(v.stats) for k,v in meters.items()})
    write_json(OUT/"profile.json",dict(passes=results,report=sha(OUT/"report.json"),script=sha(Path(__file__))))


if __name__=="__main__":
    measure()

"""Post-registration control. Same A13 backend and batched floors, swap only assess."""
from pathlib import Path
from unittest.mock import patch
from experiments.batch.runner import (batch,full,inputs,measure,planner,OUT,PLAN,read_json,
                                      write_json,sha,check)


def rebuild(s,state):
    state.setdefault("rows",[])
    full.assess(s,state)


def run():
    s = planner(batch)
    cases = list(inputs())
    rows = read_json(OUT/"measurements.json")
    samples = []
    for turn,first in enumerate(["full",*PLAN["orders"]]):
        for i,((name,args),row) in enumerate(zip(cases,rows,strict=True)):
            if not turn:
                samples.append(dict(name=name,context=row["result"][2]["contextRoot"],
                                    full=[],batch=[],metrics={}))
            entry = samples[i]
            order = [("full",rebuild),("batch",batch.assess)]
            if (first=="batch") ^ bool(i%2):
                order.reverse()
            for label,fn in order:
                with patch.object(batch,"assess",fn):
                    result,cost,ns,_ = measure(batch,s,args)
                check(result==row["result"],"Control changed behavior")
                check(entry["metrics"].setdefault(label,cost)==cost,"Cost changed")
                if turn:
                    entry[label].append(ns)
    totals = {}
    for label in ("full","batch"):
        check(all(r["metrics"][label]["calls"].get("floors",0)==r["metrics"]["batch"]["calls"].get("floors",0)
                  for r in samples),"Different floor calls")
        totals[label] = [sum(r[label][i] for r in samples) for i in range(len(PLAN["orders"]))]
    print(totals)
    write_json(OUT/"control.json",dict(source=sha(Path(__file__)),report=sha(OUT/"report.json"),
                                       ns=totals,samples=samples))


if __name__=="__main__":
    run()

"""Diagnostic replay only. Signed wall minus thread CPU is a wait proxy."""
from collections import Counter
from contextlib import ExitStack
from time import perf_counter_ns as wall, thread_time_ns as cpu
from unittest.mock import patch
from si.bridge import read_json, write_json
from wave_inversion import check
from experiments.bound import backend as bound
from . import backend
from .bench import inputs, start, timed, OUT, PLAN, MODES


def multiple(row):
    cost = row["cost"]["a23"]
    return sum(cost["calls"].values()) + sum(cost["deepCalls"].values()) >= 2


def diagnose():
    rows = read_json(OUT/"worker0.json")["rows"]
    cases = list(inputs())
    report = {}
    for m in MODES:
        env,_,_ = start(m,PLAN["artifact"])
        for _,args in cases:
            timed("a19",env,args)
        for e in env[:2]:
            e.clear()
        totals = Counter()

        def meter(fn, key):
            def invoke(*args, **kw):
                a = wall()
                b = cpu()
                result = fn(*args, **kw)
                totals[key+"Cpu"] += cpu()-b
                totals[key+"Wall"] += wall()-a
                return result
            return invoke

        def install(obj, name, key):
            stack.enter_context(patch.object(obj,name,meter(getattr(obj,name),key)))

        with ExitStack() as stack:
            for e in env[:2]:
                install(e,"run","inclusive")
                install(e.inner,"run","uncached")
            install(bound.Invocation,"call","execute")
            if m=="a24":
                install(backend.Retain,"admit","admission")
            for module in (bound,backend.tail,backend):
                for name in ("freeze","thaw"):
                    install(module,name,"convert")
                install(module,"check_data","validate")
            install(bound.ValueGuard,"__call__","validate")
            report[m] = []
            for turn in range(2):
                group = Counter()
                for row,(_,args) in zip(rows,cases,strict=True):
                    totals.clear()
                    a,b = wall(),cpu()
                    packet = timed("a19",env,args)
                    used = cpu()-b
                    elapsed = wall()-a
                    check((packet["result"],packet["cost"])==(row["result"],row["cost"][m]),"Profile drift")
                    if multiple(row):
                        totals.update(count=1,wall=elapsed,cpu=used,waitEstimate=elapsed-used)
                        group.update(totals)
                for unit in ("Wall","Cpu"):
                    group["other"+unit] = group[unit.lower()]-sum(group[k+unit] for k in ("execute","convert","validate"))
                group["memoWall"] = group["inclusiveWall"]-group["uncachedWall"]
                report[m].append(dict(group))
    write_json(OUT/"profile.json",report)

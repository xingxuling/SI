"""Balanced fresh processes. No results or timings used for selection."""
from itertools import permutations
from time import perf_counter_ns as clock
import json
import subprocess
import sys

from .backend import load
from .rules import OUT
from si.bridge import read_json,write_json,sha,root,HERE
from experiments.retain.bench import FILE, PLAN as OLD, reference,timed
from experiments.retain.memory import resident
from wave_inversion import check

MODES = ["a23","plainLRU","a24","a25","zipLRU","plainSI"]
ROUTES = dict(a23="memo",a24="compact",a25="a25",plainLRU="plainLRU",plainSI="plainSI",zipLRU="zipLRU")
WAVES = dict(OLD["waves"],idle=[[1,0,0,-1],[0,0,0,0]],high=[[1,-1,1,-1],[1,1,1,1]],
             saw=[[-1,1,0,1],[1,-1,1,0]],veer=[[0,-1,0,1],[1,1,-1,0]])
PLAN = dict(waves=WAVES,slots=[0,1,4,10],scenarios={f"s{i}":list(t) for i,t in
            enumerate(permutations(WAVES,3)) if i%4==0},artifact=OLD["artifact"],modes=MODES,
            selection="All first-slot pools >=8, remaining 4,5. One initial and one repeat pass.",
            allocation="192 records and 384 KiB charged per executor except original A23 (192 only).",
            protocol="Six rotations, independent process per mode. Clock load and both passes. Windows peak working set. No trimming.",
            gate="Pooled and all six repeat P99 lower against each baseline. Also report multiple calls separately.",
            sources={name:sha(HERE/name) for name in ("experiments/storage/backend.py","examples/storage.si",
                "experiments/compact24.py","experiments/retain/backend.py","experiments/tail/backend.py")})


def inputs():
    for name,lines in reference(PLAN)[2].items():
        groups = {}
        for i,line in enumerate(lines):
            groups.setdefault(line[0],[]).append(i)
        for pool in groups.values():
            if len(pool)>=8:
                for left in (4,5):
                    yield name,(lines,pool,0,list(range(1,12)),left)


def protocol():
    check(read_json(OUT/"seal.json")==PLAN and sha(FILE)==PLAN["artifact"],"A25 protocol drift")


def stats(x):
    return dict(hits=x.hits,misses=x.misses,size=len(x.cache),
                evict=getattr(x,"evictions",max(0,x.misses-192)),skip=getattr(x,"skips",0),
                peak=getattr(x,"peak",0),raw=getattr(x,"raw_count",0),zip=getattr(x,"zip_count",0),
                deferred=getattr(x,"deferred",0))


def worker(mode):
    import psutil
    protocol()
    tasks = list(inputs())
    proc = psutil.Process()
    before = proc.memory_info().peak_wset
    tick = clock()
    env,policy,info = load(FILE,PLAN["artifact"],mode)
    setup = clock()-tick
    check(info["route"]==ROUTES[mode],"Unexpected fallback")
    runs = []
    for turn in range(2):
        rows = []
        for _,args in tasks:
            packet = timed("a19",env,args)
            cost = packet["cost"]
            calls = sum(cost["calls"].values())+sum(cost["deepCalls"].values())
            rows.append([sum(packet["times"]),calls,root("a25",[packet["result"],cost])])
        runs.append(dict(rows=rows,cache=[stats(x) for x in env[:2]],peak=proc.memory_info().peak_wset))
    mem = proc.memory_info()
    objects = [x.cache for x in env[:2]]
    if mode!="a23":
        objects.append(env[0].rules)
    if mode=="a25":
        objects.append(env[0].table)
    return dict(mode=mode,setup=setup,info=info,runs=runs,before=before,peak=mem.peak_wset,
                commit=mem.peak_pagefile,cacheBytes=resident(objects))


def trials():
    protocol()
    for i in range(len(MODES)):
        for m in MODES[i:]+MODES[:i]:
            raw = subprocess.check_output([sys.executable,"-B","-m","experiments.storage.bench",m])
            write_json(OUT/f"{m}-{i}.json",json.loads(raw))
        print("A25 round",i+1,flush=True)


if __name__=="__main__":
    if sys.argv[1]=="trials":
        trials()
    else:
        print(json.dumps(worker(sys.argv[1])))

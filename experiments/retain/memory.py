"""Windows process high-water marks in fresh, single-arm workers."""
import json
import subprocess
import sys
from si.bridge import root, write_json
from wave_inversion import check
from .bench import MODES, OUT, PLAN, inputs, start, timed, protocol


def resident(objects):
    seen = set()
    def size(obj):
        if id(obj) in seen:
            return 0
        seen.add(id(obj))
        total = sys.getsizeof(obj)
        if isinstance(obj,dict):
            total += sum(size(k)+size(v) for k,v in obj.items())
        elif isinstance(obj,(tuple,list)):
            total += sum(map(size,obj))
        return total
    return size(objects)


def worker(mode):
    import psutil
    protocol()
    process = psutil.Process()
    cases = list(inputs())
    before = process.memory_info()
    env,_,info = start(mode,PLAN["artifact"])
    results = []
    for turn in range(2):
        for _,args in cases:
            packet = timed("a19",env,args)
            results.append(root("a20-result",[packet["result"],packet["cost"]]))
    peak = process.memory_info()
    objects = [x.cache for x in env[:2]]
    if mode=="a24":
        objects.append(env[0].rules)
    return dict(route=info["route"],before=before.rss,peakBefore=before.peak_wset,
                peakRSS=peak.peak_wset,peakCommit=peak.peak_pagefile,
                finalCache=resident(objects),digest=root("a24-memory",results))


def collect():
    records = {m:[] for m in MODES}
    for i in range(3):
        for m in MODES[::1 if i%2==0 else -1]:
            result = subprocess.check_output([sys.executable,"-B","-m","experiments.retain.memory",m])
            records[m].append(json.loads(result))
    check(len({r["digest"] for group in records.values() for r in group})==1,"Memory trial drift")
    write_json(OUT/"memory.json",records)


if __name__=="__main__":
    print(json.dumps(worker(sys.argv[1])))

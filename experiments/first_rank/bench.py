"""Paired A18/A19 cold and warm decision trials."""
import subprocess
import sys
from time import perf_counter_ns as clock
from si.bridge import read_json,write_json,root
from wave_inversion import check
from experiments.horizon.replay import reference
from .selector import measure,compile_table,batch,old,protocol
from experiments.reuse import deep
from experiments.rankcache.rank import compile_rank
from experiments.rankcache.advance import advance
from .seal import PLAN,OUT

import json

MODES = tuple(PLAN["modes"])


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


def setup():
    tick = clock()
    table,policy = compile_table()
    ready = clock()
    s = old.planner(batch)
    built = clock()
    evaluator = old.planner(deep)
    compiled = clock()
    rank,receipt = compile_rank()
    setup_ns = dict(sizing=ready-tick,planner=built-ready,evaluator=compiled-built,rank=clock()-compiled)
    policy["rank"] = receipt
    return (s,evaluator,table,rank),policy,setup_ns


def timed(mode,env,args):
    tick = clock()
    result,cost,times,start,final,details = measure(mode,*env,args)
    del start,final
    times.append(clock()-tick-sum(times))
    return dict(result=result,cost=cost,times=times,details=details)


def cold_indices(n):
    count = PLAN["coldPairs"]
    check(n>=count,"Insufficient cold sample")
    return [i*(n-1)//(count-1) for i in range(count)]


def cold_pair(i,index,args):
    payload = json.dumps(args,separators=(",",":")).encode()
    pair = dict(index=index,modes={})
    for mode in MODES[::1 if i%2==0 else -1]:
        cmd = [sys.executable,"-B","-m","experiments.first_rank.bench",mode]
        tick = clock()
        proc = subprocess.run(cmd,input=payload,stdout=subprocess.PIPE,check=True)
        elapsed = clock()-tick
        packet = json.loads(proc.stdout)
        packet["elapsed"] = elapsed
        pair["modes"][mode] = packet
    check(pair["modes"]["a18"]["result"]==pair["modes"]["a19"]["result"],"Cold drift")
    return pair


def cold_trials():
    protocol()
    cases = list(inputs())
    for i,index in enumerate(cold_indices(len(cases))):
        pair = cold_pair(i,index,cases[index][1])
        write_json(OUT/f"pair{i:03d}.json",pair)
        if i%10==9:
            print("Cold pairs",i+1,flush=True)


if __name__=="__main__":
    if sys.argv[1]=="cold":
        cold_trials()
    else:
        args = json.loads(sys.stdin.buffer.read())
        env,policy,setup_ns = setup()
        packet = timed(sys.argv[1],env,args)
        print(json.dumps(dict(**packet,policy=policy,setup=setup_ns),separators=(",",":")))

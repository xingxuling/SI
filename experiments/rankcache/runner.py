"""Independent warm workers with opposite within-state timing order."""
import subprocess
import sys
from time import perf_counter_ns as clock
from si.bridge import read_json,write_json,root
from wave_inversion import check
from experiments.horizon.replay import reference
from .selector import measure,compile_table,batch,old,protocol
from experiments.reuse import deep
from .rank import compile_rank
from .advance import advance
from .seal import PLAN,OUT

MODES = ("a17","fresh","cached")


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


def worker(index):
    protocol()
    tick = clock()
    table,policy = compile_table()
    ready = clock()
    s = old.planner(batch)
    setup = dict(policy=ready-tick,planner=clock()-ready)
    tick = clock()
    evaluator = old.planner(deep)
    setup["evaluator"] = clock()-tick
    tick = clock()
    rank,receipt = compile_rank()
    setup["rank"] = clock()-tick
    policy["rank"] = receipt
    cases = list(inputs())
    rows = []
    checkpoints = {1:{},8:{}}
    for name,args in cases:
        row = dict(name=name,cost={},details={m:[] for m in MODES},times={m:[] for m in MODES})
        for mode in MODES:
            result,cost,_,start,final,_ = measure(mode,s,evaluator,table,rank,args)
            check(row.setdefault("result",result)==result,"Warm divergence")
            row["cost"][mode] = cost
        if index==0:
            for n,store in checkpoints.items():
                if len(final["history"])>n:
                    key = start["contextRoot"]
                    store[key] = advance(s,evaluator,rank,start,n,key)
        rows.append(row)
    if index==0:
        for n,store in checkpoints.items():
            write_json(OUT/f"saved{n}.json",store)
    for order in PLAN["orders"][2*index:2*index+2]:
        for i,(_,args) in enumerate(cases):
            j = i%3
            row = rows[i]
            # Mirror the rotation too, so each pair reverses every comparison.
            if order==PLAN["orders"][2*index+1]:
                j = (-j)%3
            for mode in order[j:]+order[:j]:
                tick = clock()
                result,cost,times,initial,completed,details = measure(mode,s,evaluator,table,rank,args)
                del initial,completed
                times.append(clock()-tick-sum(times))
                check(row["result"]==result and row["cost"][mode]==cost,"Timed divergence")
                row["times"][mode].append(times)
                row["details"][mode].append(details)
    write_json(OUT/f"worker{index}.json",dict(policy=policy,setup=setup,rows=rows))


def run():
    for i in range(3):
        subprocess.run([sys.executable,"-B","-m","experiments.rankcache.runner",str(i)],check=True)
        print("A18 worker",i,"complete",flush=True)
    verify_archive()


def verify_archive():
    from .replay import audit
    for n in (1,8):
        path = OUT/f"saved{n}.json"
        digest = root("a18-bundle",read_json(path))
        subprocess.run([sys.executable,"-B","-m","experiments.rankcache.resume",str(path),
                        str(OUT/f"resumed{n}.json"),digest,str(48-n)],check=True)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["comparison"])


if __name__=="__main__":
    worker(int(sys.argv[1]))

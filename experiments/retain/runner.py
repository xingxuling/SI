"""Balanced warm comparison plus the same states replayed from cold."""
import subprocess
import sys
from si.bridge import read_json,write_json,root
from wave_inversion import check
from experiments.rankcache.advance import advance
from .bench import inputs,start,timed,protocol,trials,MODES,FILE
from experiments.first_rank.selector import measure
from time import perf_counter_ns as clock
from .seal import OUT,PLAN


def worker(index):
    protocol()
    digest = PLAN["artifact"]
    environments,times = {},{}
    for mode in MODES[::1 if index%2==0 else -1]:
        tick = clock()
        env,policy,info = start(mode,digest)
        times[mode] = dict(info,elapsed=clock()-tick)
        check(info["route"]==("memo" if mode=="a23" else "retain"),"Warm load mismatch")
        environments[mode] = env
    s,evaluator,table,rank = environments["a24"]
    cases = list(inputs())
    rows = []
    checkpoints = {1:{},8:{}}
    for name,args in cases:
        row = dict(name=name,cost={},details={m:[] for m in MODES},times={m:[] for m in MODES})
        for mode in MODES:
            result,cost,_,initial,final,_ = measure("a19",*environments[mode],args)
            check(row.setdefault("result",result)==result,"Warm divergence")
            row["cost"][mode] = cost
        if index==0:
            for n,store in checkpoints.items():
                if len(final["history"])>n:
                    key = initial["contextRoot"]
                    store[key] = advance(s,evaluator,rank,initial,n,key)
        rows.append(row)
    for m, env in environments.items():
        times[m]["firstUse"] = env[0].backend.init_ns
        times[m]["bindings"] = [getattr(x,"bind_ns",0) for x in env[:2]]
    if index==0:
        for n,store in checkpoints.items():
            write_json(OUT/f"saved{n}.json",store)
    for env in environments.values():
        for executor in env[:2]:
            executor.clear()
    cache = []
    for turn in range(2):
        for i,(_,args) in enumerate(cases):
            row = rows[i]
            for mode in MODES[::1 if (i+turn+index)%2==0 else -1]:
                sample = timed("a19",environments[mode],args)
                check(row["result"]==sample["result"] and row["cost"][mode]==sample["cost"],"Timed divergence")
                row["times"][mode].append(sample["times"])
                row["details"][mode].append(sample["details"])
        cache.append({m:[dict(hits=x.hits,misses=x.misses,size=len(x.cache),
                     peak=getattr(x,"peak",0),evictions=getattr(x,"evictions",max(0,x.misses-x.capacity)),
                     skips=getattr(x,"skips",0)) for x in env[:2]] for m,env in environments.items()})
    write_json(OUT/f"worker{index}.json",dict(cache=cache,policy=policy,setup=times,rows=rows))


def warm_trials():
    for i in range(5):
        subprocess.run([sys.executable,"-B","-m","experiments.retain.runner",str(i)],check=True)
        print("A24 warm worker",i,"complete",flush=True)
    from .failures import exercise
    exercise()
    from .profile import diagnose
    diagnose()
    from .memory import collect
    collect()
    verify_archive()


def run():
    trials()
    warm_trials()


def verify_archive():
    from .replay import audit
    for n in (1,8):
        path = OUT/f"saved{n}.json"
        digest = root("a18-bundle",read_json(path))
        subprocess.run([sys.executable,"-B","-m","experiments.retain.resume",str(path),
                        str(OUT/f"resumed{n}.json"),digest,str(48-n),str(FILE),PLAN["artifact"]],check=True)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["comparison"])


if __name__=="__main__":
    worker(int(sys.argv[1]))

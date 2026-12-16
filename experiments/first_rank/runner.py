"""Balanced warm comparison plus the same states replayed from cold."""
import subprocess
import sys
from si.bridge import read_json,write_json,root
from wave_inversion import check
from experiments.rankcache.advance import advance
from .bench import inputs,setup,timed,measure,protocol,cold_trials,MODES
from .seal import OUT,PLAN


def worker(index):
    protocol()
    env,policy,times = setup()
    s,evaluator,table,rank = env
    cases = list(inputs())
    rows = []
    checkpoints = {1:{},8:{}}
    for name,args in cases:
        row = dict(name=name,cost={},details={m:[] for m in MODES},times={m:[] for m in MODES})
        for mode in MODES:
            result,cost,_,start,final,_ = measure(mode,*env,args)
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
    for turn in range(2):
        for i,(_,args) in enumerate(cases):
            row = rows[i]
            for mode in MODES[::1 if (i+turn+index)%2==0 else -1]:
                sample = timed(mode,env,args)
                check(row["result"]==sample["result"] and row["cost"][mode]==sample["cost"],"Timed divergence")
                row["times"][mode].append(sample["times"])
                row["details"][mode].append(sample["details"])
    write_json(OUT/f"worker{index}.json",dict(policy=policy,setup=times,rows=rows))


def warm_trials():
    for i in range(3):
        subprocess.run([sys.executable,"-B","-m","experiments.first_rank.runner",str(i)],check=True)
        print("A19 warm worker",i,"complete",flush=True)
    verify_archive()


def run():
    cold_trials()
    warm_trials()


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

"""Time to first result and to eight decisions in each fresh process."""
import json
import subprocess
import sys
from time import perf_counter_ns as clock
from si.bridge import read_json,write_json,root,sha
from wave_inversion import check
from experiments.first_rank.bench import setup,timed
from experiments.horizon.replay import reference
from experiments.lazy.backend import load as baseline
from experiments.artifact.bench import FILE
from .backend import load
from .seal import PLAN,OUT

PIN = "80421149e754c4a6d7e98f3fe34972eee3b24b324e3698eba2b77eae804108cf"
MODES = tuple(PLAN["modes"])



def protocol():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Protocol drift")
    check(sha(OUT.parents[2]/"experiments/bound/backend.py")==PLAN["source"],"Changed loader")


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


def cold_indices(n):
    count = PLAN["coldPairs"]
    check(n>=count,"Insufficient cold sample")
    return [i*(n-1)//(count-1) for i in range(count)]


def start(mode,digest):
    check(mode in MODES,"Unknown arm")
    return (load if mode=="a22" else baseline)(FILE,digest)


def child(mode,digest):
    env,policy,info = start(mode,digest)
    for i in range(PLAN["sessionSize"]):
        args = json.loads(sys.stdin.buffer.readline())
        packet = timed("a19",env,args)
        data = dict(binding=[getattr(x,"bind_ns",0) for x in env[:2]],init=getattr(env[0].backend,"init_ns",0),key=root("a20-result",[packet["result"],packet["cost"]]),times=packet["times"])
        if i==0:
            data.update(setup=info,policy=policy)
        print(json.dumps(data,separators=(",",":")),flush=True)


def session(mode,digest,requests):
    cmd = [sys.executable,"-B","-m","experiments.bound.bench",mode,digest]
    replies = []
    tick = clock()
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for payload in requests:
            proc.stdin.write(payload)
            proc.stdin.flush()
            line = proc.stdout.readline()
            check(line,"Missing reply")
            replies.append((clock()-tick,line))
        proc.stdin.close()
        check(proc.wait(timeout=90)==0,"Worker failed")
    elapsed = clock()-tick
    result = [json.loads(line) for _,line in replies]
    return dict(first=replies[0][0],elapsed=elapsed,arrival=[t for t,_ in replies],
                setup=result[0]["setup"],policy=result[0]["policy"],
                binding=[v["binding"] for v in result],init=[v["init"] for v in result],keys=[v["key"] for v in result],phases=[v["times"] for v in result])


def trials():
    protocol()
    digest = PLAN["artifact"]
    cases = list(inputs())
    print("Loaded",FILE.stat().st_size,"bytes;",len(cases),"states",flush=True)
    for i,index in enumerate(cold_indices(len(cases))):
        requests = [json.dumps(cases[(index+j)%len(cases)][1],separators=(",",":")).encode()+b"\n"
                    for j in range(PLAN["sessionSize"])]
        modes = {m:session(m,digest,requests) for m in MODES[::1 if i%2==0 else -1]}
        check(modes["a22"]["keys"]==modes["a21"]["keys"],"Session drift")
        check(modes["a21"]["setup"]["route"]=="lazy" and modes["a22"]["setup"]["route"]=="bound","Unexpected fallback")
        write_json(OUT/f"pair{i:03d}.json",dict(index=index,modes=modes))
        if i%10==9:
            print("Pairs",i+1,flush=True)


if __name__=="__main__":
    if sys.argv[1]=="trials":
        trials()
    else:
        child(*sys.argv[1:])

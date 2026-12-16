"""Time to first result and to eight decisions in each fresh process."""
import json
import subprocess
import sys
from time import perf_counter_ns as clock
from si.bridge import read_json,write_json,root,sha
from wave_inversion import check
from experiments.first_rank.bench import setup,timed
from experiments.horizon.replay import reference
from .bundle import generate,load
from .seal import PLAN,OUT

PIN = "3384eb30cba815f0e2256678ff61a6e46e13ff015ba373b41e745e4ad2573806"
MODES = tuple(PLAN["modes"])
FILE = OUT/"decision.json"


def protocol():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Protocol drift")
    check(sha(OUT.parents[2]/"experiments/artifact/bundle.py")==PLAN["source"],"Changed loader")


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
    if mode=="a19":
        env,policy,times = setup()
        return env,policy,dict(route="compile",**times)
    check(mode=="a20","Unknown mode")
    return load(FILE,digest)


def child(mode,digest):
    env,policy,info = start(mode,digest)
    for i in range(PLAN["sessionSize"]):
        args = json.loads(sys.stdin.buffer.readline())
        packet = timed("a19",env,args)
        data = dict(key=root("a20-result",[packet["result"],packet["cost"]]),times=packet["times"])
        if i==0:
            data.update(setup=info,policy=policy)
        print(json.dumps(data,separators=(",",":")),flush=True)


def session(mode,digest,requests):
    cmd = [sys.executable,"-B","-m","experiments.artifact.bench",mode,digest]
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
                keys=[v["key"] for v in result],phases=[v["times"] for v in result])


def build():
    tick = clock()
    data = json.loads(subprocess.check_output([sys.executable,"-B","-m","experiments.artifact.bench","generate"]))
    data["elapsed"] = clock()-tick
    write_json(OUT/"generation.json",data)
    return data


def trials():
    protocol()
    artifact = build()
    cases = list(inputs())
    print("Generated",artifact["bytes"],"bytes;",len(cases),"states",flush=True)
    for i,index in enumerate(cold_indices(len(cases))):
        requests = [json.dumps(cases[(index+j)%len(cases)][1],separators=(",",":")).encode()+b"\n"
                    for j in range(PLAN["sessionSize"])]
        modes = {m:session(m,artifact["digest"],requests) for m in MODES[::1 if i%2==0 else -1]}
        check(modes["a19"]["keys"]==modes["a20"]["keys"],"Session drift")
        check(modes["a20"]["setup"]["route"]=="direct","Unexpected fallback")
        write_json(OUT/f"pair{i:03d}.json",dict(index=index,modes=modes))
        if i%10==9:
            print("Pairs",i+1,flush=True)


if __name__=="__main__":
    if sys.argv[1]=="trials":
        trials()
    elif sys.argv[1]=="generate":
        print(json.dumps(generate(FILE)))
    else:
        child(*sys.argv[1:])

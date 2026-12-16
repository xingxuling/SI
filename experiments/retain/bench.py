"""Time to first result and to eight decisions in each fresh process."""
import json
import subprocess
import sys
from time import perf_counter_ns as clock
from si.bridge import read_json,write_json,root,sha
from wave_inversion import check
from experiments.first_rank.bench import setup,timed
from experiments.horizon.replay import reference
from experiments.tail.backend import load as baseline
from experiments.artifact.bench import FILE
from .backend import load
from .seal import PLAN,OUT

PIN = "c74f318530a73fbf5aaa794ef30327a5dde999542478adbbdb48a85452f1c49c"
MODES = tuple(PLAN["modes"])



def protocol():
    check(sha(OUT/"indices.json")=="e425d6a24c54eefe41d5bf49ebb01ce23acc9bdca425efad82c486c682285ff4","Selection drift")
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Protocol drift")
    check(sha(OUT.parents[2]/"experiments/retain/backend.py")==PLAN["source"],"Changed loader")


def candidates():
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


def inputs():
    take = read_json(OUT/"indices.json")
    items = list(candidates())
    for i in take:
        yield items[i]


def select():
    from itertools import zip_longest
    env,_,_ = baseline(FILE, PLAN["artifact"])
    groups = [[],[],[]]
    for i,(_,args) in enumerate(candidates()):
        cost = timed("a19",env,args)["cost"]
        calls = sum(cost["calls"].values())+sum(cost["deepCalls"].values())
        groups[min(2,calls)].append(i)
    def spaced(group):
        if len(group)<=160:
            return group
        return [group[j*(len(group)-1)//159] for j in range(160)]
    print("Candidate counts",list(map(len,groups)),flush=True)
    return [i for row in zip_longest(*map(spaced,groups[::-1])) for i in row if i is not None]


def cold_indices(n):
    count = PLAN["coldPairs"]
    check(n>=count,"Insufficient cold sample")
    return [i*(n-1)//(count-1) for i in range(count)]


def start(mode,digest):
    check(mode in MODES,"Unknown arm")
    return (load if mode=="a24" else baseline)(FILE,digest)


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
    cmd = [sys.executable,"-B","-m","experiments.retain.bench",mode,digest]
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
        check(modes["a24"]["keys"]==modes["a23"]["keys"],"Session drift")
        check(modes["a23"]["setup"]["route"]=="memo" and modes["a24"]["setup"]["route"]=="retain","Unexpected fallback")
        write_json(OUT/f"pair{i:03d}.json",dict(index=index,modes=modes))
        if i%10==9:
            print("Pairs",i+1,flush=True)


if __name__=="__main__":
    if sys.argv[1]=="trials":
        trials()
    else:
        child(*sys.argv[1:])

"""A24 supplemental storage ablation. Same admission, different representation."""
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns as clock
import zlib

from si.bridge import read_json, write_json, root, sha
from wave_inversion import check
from experiments.retain.backend import Retain, load, MAX_FUEL, check_data
from experiments.retain.bench import start, timed, PLAN, FILE, OUT, reference, protocol
from experiments.retain.memory import resident
from experiments.first_rank.replay import summarize, compare

MODES = ("a23","a24","compact")
SLOTS = [0,2,4,11]


def compress(value):
    # Exact preservation even of unusual Unicode atoms. No lossy hashes.
    raw = json.dumps(value,ensure_ascii=False,separators=(",",":")).encode("utf8","surrogatepass")
    return zlib.compress(raw,1)


class Compact(Retain):
    def run(self,args,entry,fuel=100_000):
        if (type(entry) is not str or entry!=self.entry or type(args) is not list
                or len(args)!=1 or type(fuel) is not int or not 0<=fuel<=MAX_FUEL):
            return self.inner.run(args,entry,fuel)
        check_data(args[0])
        key = compress(args[0])
        record = self.cache.get(key)
        if record is None:
            self.misses += 1
            result = self.inner.run(args,entry,fuel)
            self.admit(key,dict(result,value=compress(result["value"])))
            return result
        _,size,hits,value,used,digest = record
        if fuel<used:
            return self.inner.run(args,entry,fuel)
        self.cache[key] = (self.priority(used,hits+1,size),size,hits+1,value,used,digest)
        self.cache.move_to_end(key)
        self.counts[entry] += 1
        self.hits += 1
        return dict(status="EXECUTED",value=json.loads(zlib.decompress(value).decode("utf8","surrogatepass")),
                    primitiveFuel=used,artifactRoot=digest)


def compact_load(path,trusted):
    env,policy,info = load(path,trusted)
    if info["route"]!="retain":
        return env,policy,info
    tick = clock()
    env = (*(Compact(e.inner,e.entry,e.rules) for e in env[:2]),*env[2:])
    return env,policy,dict(info,route="compact",wrapCompact=clock()-tick)


def cases():
    # Different observation slots, all first-prefix groups of size >= 8.
    for lines in reference(dict(PLAN,slots=SLOTS))[2].values():
        groups = {}
        for i,line in enumerate(lines):
            groups.setdefault(line[0],[]).append(i)
        for pool in groups.values():
            if len(pool)>=8:
                for left in (4,5):
                    yield lines,pool,0,list(range(1,12)),left


def worker(m):
    import psutil
    protocol()
    tasks = list(cases())
    tick = clock()
    env,_,info = compact_load(FILE,PLAN["artifact"]) if m=="compact" else start(m,PLAN["artifact"])
    setup = clock()-tick
    check(info["route"]==dict(a23="memo",a24="retain",compact="compact")[m],"Unexpected route")
    runs = []
    for _ in range(2):
        rows = []
        for args in tasks:
            packet = timed("a19",env,args)
            cost = packet["cost"]
            calls = sum(cost["calls"].values())+sum(cost["deepCalls"].values())
            rows.append([sum(packet["times"]),calls,root("a20-result",[packet["result"],cost])])
        runs.append(rows)
    peak = psutil.Process().memory_info().peak_wset
    objects = [x.cache for x in env[:2]]
    if m!="a23":
        objects.append(env[0].rules)
    return dict(setup=setup,runs=runs,peak=peak,cacheBytes=resident(objects),
                entries=[len(x.cache) for x in env[:2]],hits=[x.hits for x in env[:2]])


def audit(data):
    ref = [r[1:] for r in data["a23"][0]["runs"][0]]
    check(len(ref)==len(list(cases())),"Wrong cohort")
    result = {}
    for m in MODES:
        groups = []
        for w in data[m]:
            for run in w["runs"]:
                check([r[1:] for r in run]==ref,"Output or budget mismatch")
            groups.append([ns for ns,calls,_ in w["runs"][1] if calls>=2])
        check(len(groups)==5 and groups[0],"Insufficient coverage")
        result[m] = dict(**summarize(sum(groups,[])),workers=list(map(summarize,groups)),
                         peak=max(w["peak"] for w in data[m]),cacheBytes=data[m][0]["cacheBytes"],
                         hits=data[m][0]["hits"],entries=data[m][0]["entries"])
    return dict(source=sha(Path(__file__)),slots=SLOTS,states=len(ref),repeat=result,
                comparison=compare(result["compact"],result["a23"]))


if __name__=="__main__":
    if len(sys.argv)>1:
        print(json.dumps(worker(sys.argv[1])))
    else:
        data = {m:[] for m in MODES}
        for i in range(5):
            order = MODES[i%3:]+MODES[:i%3]
            for m in order[::1 if i%2==0 else -1]:
                raw = subprocess.check_output([sys.executable,"-B","-m","experiments.compact24",m])
                data[m].append(json.loads(raw))
            print("Storage comparison",i+1,flush=True)
        report = audit(data)
        write_json(OUT/"storage.json",dict(data=data,report=report))
        print(report["comparison"])

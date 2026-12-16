"""Crossed A26 audit. The original A23 is outside the byte-limited factorial."""
import sys
import subprocess
from collections import Counter
from .bench import OUT, PLAN, MODES, ROUTES, FILE, HERE, protocol, inputs, trials
from .backend import load
from .failures import CASES,exercise
from si.bridge import sha,read_json,write_json,root
from wave_inversion import check
from experiments.first_rank.selector import measure
from experiments.first_rank.replay import summarize,compare
from experiments.revalue.check import validator
from experiments.rankcache.advance import advance

PIN = "6403761bd32b98c5b54626ac86af8e3590f33589829d34e0b4797bd352336163"


def reference_rows():
    envs = [load(FILE,PLAN["artifact"],m)[0] for m in ("a25","a26")]
    rows,seen,checks = [],set(),{}
    saves = {1:{},8:{}}
    for name,args in inputs():
        lines,pool,cur,_,left = args
        a,b = [measure("a19",*env,args) for env in envs]
        check(all(a[k]==b[k] for k in (0,1,3,4)),"Initial/final state, history or budget drift")
        result,cost,_,initial,final,_ = a
        if name not in checks:
            checks[name] = validator(lines)
        checks[name](tuple(pool),cur,left,"live48",*result)
        key = initial["contextRoot"]
        check(key not in seen,"Duplicate state")
        seen.add(key)
        rows.append(dict(result=result,cost=cost,final=final))
        s,e,_,rank = envs[1]
        for n in saves:
            if len(final["history"])>n:
                saves[n][key] = advance(s,e,rank,initial,n,key)
    return rows,saves


def metrics(workers,label):
    groups = []
    for w in workers:
        series = [ns for t,run in enumerate(w["runs"]) if label!="first" or t==0
                  for ns,calls,_ in run["rows"]
                  if (label not in ("repeat","complex") or t==1) and (label!="complex" or calls>=2)]
        if label=="total":
            series[0] += w["setup"]
        groups.append(series)
    return dict(**summarize(sum(groups,[])),workers=list(map(summarize,groups)))


def audit():
    protocol()
    check(sha(OUT/"seal.json")==PIN,"Protocol hash drift")
    rows,saves = reference_rows()
    results = [[sum(r["cost"]["calls"].values())+sum(r["cost"]["deepCalls"].values()),
                root("a26",[r["result"],r["cost"]])] for r in rows]
    finals = {r["final"]["contextRoot"]:r["final"] for r in rows}
    resumes = {}
    for n,group in saves.items():
        check(group and read_json(OUT/f"saved{n}.json")==group,"Checkpoint coverage")
        check(read_json(OUT/f"resumed{n}.json")=={k:finals[k] for k in group},"Continuation drift")
        resumes[str(n)] = len(group)
    errors = read_json(OUT/"failures.json")
    key = results[errors["index"]][1]
    check(set(errors["cases"])==set(CASES) and errors["direct"]["key"]==key and
          errors["direct"]["setup"]["route"]=="a26","Invalid fallback control")
    for name,rec in errors["cases"].items():
        check(rec["key"]==key and rec["setup"]["route"]=="fallback" and
              rec["setup"]["reason"]==CASES[name],"Fallback drift")
    arms = {}
    for m in MODES:
        workers = [read_json(OUT/f"{m}-{i}.json") for i in range(len(MODES))]
        for w in workers:
            check(w["mode"]==m and w["info"]["route"]==ROUTES[m] and len(w["runs"])==2,"Arm mismatch")
            check(w["setup"]>=sum(v for k,v in w["info"].items() if k!="route") and
                  w["peak"]>=w["runs"][1]["peak"]>=w["runs"][0]["peak"]>=w["before"],"Clock or memory drift")
            for t,run in enumerate(w["runs"],1):
                check([r[1:] for r in run["rows"]]==results and all(r[0]>0 for r in run["rows"]),"Timed result drift")
                if m not in ("a26","frozen"):
                    check(run["cache"]==workers[0]["runs"][t-1]["cache"],"Non-deterministic policy")
                for item,k in zip(run["cache"],("calls","deepCalls"),strict=True):
                    check(item["hits"]+item["misses"]==t*sum(sum(r["cost"][k].values()) for r in rows),
                          "Logical call drift")
                    check(item["misses"]==item["skip"]+item["size"]+item["evict"] and item["size"]<=192,
                          "Eviction drift")
                    check(0<item["peak"]<=384*1024,"Memory budget drift")
                    if m in ("a26","frozen"):
                        f = item["feedback"]
                        events = sum(f["events"].values())
                        check(item["hits"]<=events<=item["hits"]+item["evict"],"Feedback coverage")
                        check(0<=f["changes"]<=events and len(f["states"])==24,"Update drift")
                        if m=="frozen":
                            check(f["changes"]==f["overrides"]==0 and set(f["states"])=={"neutral"},"Frozen drift")
                    if m=="a25":
                        check(item["raw"]+item["zip"]==item["size"]+item["evict"],"Admission drift")
        arm = {label:metrics(workers,label) for label in ("total","first","repeat","complex")}
        arm.update(peak=max(w["peak"] for w in workers),peaks=[w["peak"] for w in workers],
                   cacheBytes=max(w["cacheBytes"] for w in workers),cache=[w["runs"][1]["cache"] for w in workers])
        arms[m] = arm
    pairs = [("a26",m) for m in MODES if m!="a26"]
    contrasts = {a+"-vs-"+b:{k:compare(arms[a][k],arms[b][k]) for k in ("total","repeat","complex")}
                 for a,b in pairs}
    paths = [HERE/"evidence/online/a25/choices.json",*sorted((HERE/"experiments/feedback").glob("*.py")),FILE,HERE/"evidence/online/a24/prices.json",
             *[OUT/f"{m}-{i}.json" for m in MODES for i in range(len(MODES))],
             *[OUT/f"{k}.json" for k in ("seal","updates","failures","saved1","saved8","resumed1","resumed8")]]
    work = Counter()
    for row in rows:
        work.update(states=1,steps=len(row["final"]["history"]),fuel=row["cost"]["fuel"],
                    partitions=row["final"]["partitions"])
    return dict(status="PASS_BOUNDED",work=dict(work),arms=arms,contrasts=contrasts,resumes=resumes,
                failures=list(CASES),hashes={p.relative_to(HERE).as_posix():sha(p) for p in paths})


def verify_archive():
    rows,saves = reference_rows()
    exercise(rows)
    for n,group in saves.items():
        src = OUT/f"saved{n}.json"
        write_json(src,group)
        subprocess.run([sys.executable,"-B","-m","experiments.feedback.resume",str(src),
                        str(OUT/f"resumed{n}.json"),root("a18-bundle",group),str(48-n),
                        str(FILE),PLAN["artifact"]],check=True)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["contrasts"]["a26-vs-a24"]["repeat"])


def run():
    trials()
    verify_archive()


if __name__=="__main__":
    check(audit()==read_json(OUT/"report.json"),"A26 evidence drift")
    print("PASS_BOUNDED A26")

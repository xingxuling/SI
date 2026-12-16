"""A12: decision intervals and checkpoint resumption on held-out SI waveforms."""
from functools import cache
import json
import subprocess

from ai_review import COMPILER, BOOT, VM
from si.bridge import read_json, write_json, sha
from si.core import Session
from wave_inversion import build_inverter, catalog, emit, replay, inventory, items, linked, check
from experiments.design.oracle import optimizer
from experiments.revalue.seal import OUT as A11, PLAN as OLD_PLAN
from .seal import OUT,PLAN
from .selector import advance,begin,build,decide,summarize
from si.bridge import root
import sys
from time import perf_counter_ns as clock

PIN = "b34c713b4876c4bbe8430dcd55e0f2539a9789c76d7471fc50925d7b47f1067e"

def predict(session):
    law = build_inverter(session)
    models, reference, _ = catalog(session,list("abcd"))
    operators, tapes = [], {label:[] for label in PLAN["waves"]}
    for key in sorted(models):
        model = models[key]
        image,_,_ = emit(session,law,model,model[3])
        operators.append([inventory(key),image["imageRoot"]])
        for label,(past,now) in PLAN["waves"].items():
            frames = replay(session,image,dict(past=past,now=now,steps=3),reference[key])
            tapes[label].append([x for frame in frames for x in frame["next"]])
    return operators,tapes


def table(plan,tapes,name):
    return [[tapes[w][i][p] for w in plan["scenarios"][name] for p in plan["slots"]] for i in range(54)]


def evaluate(session,lines,name,budgets,targets,calls,saved,timing):
    solve = optimizer(lines)

    @cache
    def decision(mode,pool,current,available,left):
        tick = clock()
        if mode=="delta8":
            start = begin(session,lines,pool,current,available,left)
            key = start["contextRoot"]
            state = advance(session,start,8,key)
            value,score,work = summarize(state)
            if work["pending"]:
                saved[key] = state
        else:
            value,score,work = decide(session,lines,mode,pool,current,available,left)
        timing.append(clock()-tick)
        calls.append([name,mode,pool,current,available,left,value,score,work])
        return len(calls)-1

    @cache
    def retain(pool,p,v):
        rows = linked([["prediction",f"m{i}",lines[i][p]] for i in pool])
        value = session.run([v,rows],"survivors")["value"]
        return tuple(int(k[1:]) for k in items(value))

    def policy(mode,budget):
        pool,available = tuple(range(54)),tuple(range(12))
        current,left,events = 0,budget,[]
        while len(pool)>1:
            ref = None
            if not events:
                p = 0
            elif mode=="oracle":
                p = solve(pool,current,available,left)[2]
                if p is None:
                    return events,"stop",None
            else:
                ref = decision(mode,pool,current,available,left)
                action = calls[ref][6]
                if isinstance(action,str):
                    return events,action,ref
                p = action
            left -= 1+2*(p//4!=current)
            check(p in available and left>=0,"Repeated probe or cost overrun")
            current = p//4
            available = tuple(q for q in available if q!=p)
            v = yield p
            pool = retain(pool,p,v) if mode!="oracle" else tuple(i for i in pool if lines[i][p]==v)
            events.append([p,v,left,pool,ref])
        return events,"unique",None

    trials = []
    for budget in budgets:
        for mode in PLAN["modes"]:
            for target in targets:
                gen = policy(mode,budget)
                answer = None
                while True:
                    try:
                        p = gen.send(answer)
                    except StopIteration as done:
                        trials.append([name,budget,mode,target,*done.value])
                        break
                    answer = lines[target][p]
    return trials


def project(calls):
    # Project each visited state in blocks to keep expressions bounded.
    results = [row[6] if isinstance(row[6],str) else "p"+str(row[6]) for row in calls]
    state = {}
    for start in range(0,len(results),300):
        lines = ["reality Revalue {"]
        for base in range(start,min(start+300,len(results)),20):
            indexes = range(base,min(base+20,len(results)))
            expr = '"unseen"'
            for i in indexes:
                expr = f'choose((k == "s{i}"), "{results[i]}", {expr})'
            lines.append(f"  reckon step{base}(k : Text) -> Text = {expr}")
            lines.extend(f'  facet row.p{i} : Text = step{base}("s{i}")' for i in indexes)
        src,code = OUT/f"h{start}.rcl",OUT/f"h{start}.rbc"
        src.write_text("\n".join(lines+["}",""]),encoding="utf-8",newline="\n")
        subprocess.run([COMPILER,BOOT,src,code],check=True,timeout=90,capture_output=True)
        state.update(json.loads(subprocess.check_output([VM,code],timeout=60))["state"])
    check(state=={f"row.p{i}":v for i,v in enumerate(results)},"RCL mismatch")
    write_json(OUT/"native.json",state)


def run():
    from .replay import audit
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"A12 plan changed")
    s = Session()
    operators,tapes = predict(s)
    image = build(s)
    calls,trials = [],[]
    saved = {}
    timing,regression = [],[]
    for label,target in (("swell",9),("edge",43)):
        old = table(OLD_PLAN,read_json(A11/"tapes.json"),label)
        regression.extend(evaluate(s,old,"old-"+label,[6],[target],calls,saved,timing))
    for name in PLAN["scenarios"]:
        trials.extend(evaluate(s,table(PLAN,tapes,name),name,PLAN["budgets"],range(54),calls,saved,timing))
    check(saved,"No pending branch was checkpointed")
    write_json(OUT/"saved.json",saved)
    tick = clock()
    proc = subprocess.run([sys.executable,"-B","-m","experiments.incremental.resume",str(OUT/"saved.json"),
                    str(OUT/"resumed.json"),"--digest",root("a12-bundle",saved),"--extra","40"],
                   check=True,timeout=300,capture_output=True)
    elapsed = clock()-tick
    init,advance_ns = map(int,proc.stdout.splitlines()[0].split())
    write_json(OUT/"timing.json",dict(selectorNs=timing,coldProcessNs=elapsed,initNs=init,advanceNs=advance_ns))
    for name,value in dict(operators=operators,tapes=tapes,image=image,calls=calls,trials=trials,
                           regression=regression).items():
        write_json(OUT/f"{name}.json",value)
    project(calls)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["status"],report["budgets"]["6"])


if __name__=="__main__":
    run()

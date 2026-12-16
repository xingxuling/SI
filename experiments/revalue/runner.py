"""A11: decision intervals and checkpoint resumption on held-out SI waveforms."""
from functools import cache
import json
import subprocess

from ai_review import COMPILER, BOOT, VM
from si.bridge import read_json, write_json, sha
from si.core import Session
from wave_inversion import build_inverter, catalog, emit, replay, inventory, items, linked, check
from experiments.design.oracle import optimizer
from experiments.allocation.seal import OUT as A10, PLAN as OLD_PLAN
from .seal import OUT,PLAN
from .selector import advance,begin,build,decide,summarize
from si.bridge import root
import sys

PIN = "dba0f6607ddb2559bfc2c328d2ca188da0ac65773ec0a25aefb0a8a020ab528e"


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


def evaluate(session,lines,name,budgets,targets,calls,saved):
    solve = optimizer(lines)

    @cache
    def decision(mode,pool,current,available,left):
        if mode=="live8":
            start = begin(session,lines,pool,current,available,left)
            key = start["contextRoot"]
            state = advance(session,start,8,key)
            value,score,work = summarize(state)
            if work["pending"]:
                saved[key] = state
        else:
            value,score,work = decide(session,lines,mode,pool,current,available,left)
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


def old_targets():
    paths = {(t,m):[e[0] for e in events] for n,b,m,t,events,*_ in read_json(A10/"trials.json")
             if n=="even" and b==6 and m in ("order8","gain8")}
    targets = [i for i in range(54) if paths[i,"order8"]!=paths[i,"gain8"]]
    check(len(targets)==42,"Changed A10 cohort")
    return targets


def run():
    from .replay import audit
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"A11 plan changed")
    s = Session()
    operators,tapes = predict(s)
    image = build(s)
    calls,trials = [],[]
    saved = {}
    old = table(OLD_PLAN,read_json(A10/"tapes.json"),"even")
    targets = old_targets()
    regression = evaluate(s,old,"a10",[6],targets,calls,saved)
    for name in PLAN["scenarios"]:
        trials.extend(evaluate(s,table(PLAN,tapes,name),name,PLAN["budgets"],range(54),calls,saved))
    check(saved,"No pending branch was checkpointed")
    write_json(OUT/"saved.json",saved)
    subprocess.run([sys.executable,"-B","-m","experiments.revalue.resume",str(OUT/"saved.json"),
                    str(OUT/"resumed.json"),"--digest",root("a11-bundle",saved),"--extra","40"],
                   check=True,timeout=300,capture_output=True)
    for name,value in dict(operators=operators,tapes=tapes,image=image,calls=calls,trials=trials,
                           regression=regression).items():
        write_json(OUT/f"{name}.json",value)
    project(calls)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["status"],report["budgets"]["6"])


if __name__=="__main__":
    run()

"""Execute SI and charge for each observation and change of initial state."""
from collections import Counter
from functools import cache
import json
import subprocess

from ai_review import COMPILER, BOOT, VM
from si.bridge import read_json, write_json, sha
from si.core import Session
from wave_inversion import build_inverter, catalog, emit, replay, inventory, items, linked, check
from .seal import OUT, PLAN
from .selector import build, select
from .oracle import optimizer

PIN = "a1c1e94b3c4f0e7db262d3d0f69db4d9815b4243e98160637edad59cf20c6e92"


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


def baseline(mode,lines,pool,current,available,left):
    for group in ([current,1] if mode=="fixed" and current==0 else [current]):
        options = [(max(Counter(lines[i][p] for i in pool).values()),p)
                   for p in available if p//4==group]
        if options and min(options)[0]<len(pool):
            return min(options)[1] if left>=1+2*(group!=current) else "budget"
    return "restricted"


def evaluate(session,tapes):
    calls, trials = [], []
    for scenario,names in PLAN["scenarios"].items():
        lines = [[tapes[w][i][p] for w in names for p in PLAN["slots"]] for i in range(54)]
        solve = optimizer(lines)

        @cache
        def decision(pool,current,available,left):
            value,fuel = select(session,lines,pool,available,current,left)
            calls.append([scenario,pool,current,available,left,value,fuel])
            return len(calls)-1

        @cache
        def filter_si(pool,p,v):
            rows = linked([["prediction",f"m{i}",lines[i][p]] for i in pool])
            value = session.run([v,rows],"survivors")["value"]
            return tuple(int(k[1:]) for k in items(value))

        def policy(mode,budget):
            pool,available = tuple(range(54)),tuple(range(12))
            current,left,events = 0,budget,[]
            while len(pool)>1:
                ref = None
                if not events:
                    p = PLAN["first"]
                elif mode=="si":
                    ref = decision(pool,current,available,left)
                    action = calls[ref][5]
                    if isinstance(action,str):
                        return events,action,ref
                    p = int(action[1][1:])
                    check(action[0]==("read" if p//4==current else "switch"),"Bad action")
                elif mode=="oracle":
                    p = solve(pool,current,available,left)[2]
                    if p is None:
                        return events,"stop",None
                else:
                    p = baseline(mode,lines,pool,current,available,left)
                    if isinstance(p,str):
                        return events,p,None
                left -= 1+2*(p//4!=current)
                check(p in available and left>=0,"Repeated probe or cost overrun")
                current = p//4
                available = tuple(q for q in available if q!=p)
                v = yield p
                pool = filter_si(pool,p,v) if mode=="si" else tuple(i for i in pool if lines[i][p]==v)
                events.append([p,v,left,pool,ref])
            return events,"unique",None

        for budget in PLAN["budgets"]:
            for mode in PLAN["modes"]:
                if mode=="oracle" and budget>6:
                    continue
                for target in range(54):
                    gen = policy(mode,budget)
                    answer = None
                    while True:
                        try:
                            p = gen.send(answer)
                        except StopIteration as done:
                            trials.append([scenario,budget,mode,target,*done.value])
                            break
                        answer = lines[target][p]
    return calls,trials


def project(calls):
    # Replay the chosen actions, including explicit stop reasons.
    results = [v if isinstance(v,str) else "-".join(v) for *_,v,_ in calls]
    lines = ["reality ExperimentDesign {"]
    for base in range(0,len(results),20):
        indexes = range(base,min(base+20,len(results)))
        expr = '"unseen"'
        for i in indexes:
            expr = f'choose((k == "s{i}"), "{results[i]}", {expr})'
        lines.append(f"  reckon step{base}(k : Text) -> Text = {expr}")
        lines.extend(f'  facet row.p{i} : Text = step{base}("s{i}")' for i in indexes)
    src,code = OUT/"design.rcl",OUT/"design.rbc"
    src.write_text("\n".join(lines+["}",""]),encoding="utf-8",newline="\n")
    subprocess.run([COMPILER,BOOT,src,code],check=True,timeout=90,capture_output=True)
    state = json.loads(subprocess.check_output([VM,code],timeout=60))["state"]
    check(state=={f"row.p{i}":v for i,v in enumerate(results)},"RCL mapping mismatch")
    write_json(OUT/"native.json",state)


def run():
    from .replay import audit
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"A7 protocol changed")
    s = Session()
    operators,tapes = predict(s)
    image = build(s)
    calls,trials = evaluate(s,tapes)
    for name,value in dict(operators=operators,tapes=tapes,image=image,calls=calls,trials=trials).items():
        write_json(OUT/f"{name}.json",value)
    project(calls)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["status"],report["budgets"]["6"])


if __name__=="__main__":
    run()

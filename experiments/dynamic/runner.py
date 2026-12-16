"""A6 scalar-by-scalar policy execution over exact SI-generated wave responses."""
from collections import Counter
from functools import cache
import json
import subprocess

from ai_review import BOOT, COMPILER, VM
from si.bridge import read_json, write_json, sha
from si.core import Session
from wave_inversion import build_inverter, catalog, emit, replay, inventory, items, linked, check
from .seal import OUT, PLAN
from .selector import build, choose

PIN = "6c4d42dae1d187ee20f733b1f7f529b0b1fdd1aed0628fe6cf2185fed9ab73ef"


def predict(s):
    law = build_inverter(s)
    models, oracle, _ = catalog(s,list("abcd"))
    waves = PLAN["test"]+[PLAN["rescue"]]
    tapes = {w[0]:[] for w in waves}
    operators = []
    for key in sorted(models):
        model = models[key]
        image,_,_ = emit(s,law,model,model[3])
        operators.append([inventory(key),image["imageRoot"]])
        for label,past,now,*_ in waves:
            frames = replay(s,image,dict(past=past,now=now,steps=3),oracle[key])
            tapes[label].append([x for frame in frames for x in frame["next"]])
    return operators,tapes


def evaluate(s,tapes):
    calls, traces, extra = [], [], []

    @cache
    def pick(label,pool,positions):
        p,worst,fuel = choose(s,tapes[label],pool,positions)
        calls.append([label,pool,positions,p,worst,fuel])
        return len(calls)-1

    @cache
    def survivors(label,pool,p,reading):
        rows = linked([["prediction",f"m{i}",tapes[label][i][p]] for i in pool])
        value = s.run([reading,rows],"survivors")["value"]
        return tuple(int(k[1:]) for k in items(value))

    def policy(label,mode,first,pool):
        lines = tapes[label]
        positions = list(range(12))
        events = []
        while positions and len(pool)>1:
            ref = None
            if first is not None and not events:
                p = first
            elif mode=="late":
                p = min(positions,key=lambda x:x<8)
            elif mode=="si":
                ref = pick(label,pool,tuple(positions))
                p = calls[ref][3]
            else:
                scores = [(max(Counter(lines[i][q] for i in pool).values()),q) for q in positions]
                worst,p = min(scores)
                if worst==len(pool):
                    p = None
            if p is None:
                return events,pool,ref
            positions.remove(p)
            reading = yield p
            if mode=="si":
                pool = survivors(label,pool,p,reading)
            else:
                pool = tuple(i for i in pool if lines[i][p]==reading)
            events.append([p,reading,pool,ref])
        return events,pool,None

    def drive(label,target,mode,first,pool):
        gen = policy(label,mode,first,pool)
        answer = None
        while True:
            try:
                p = gen.send(answer)
            except StopIteration as done:
                return done.value
            answer = tapes[label][target][p]

    for label,_,_,first in PLAN["test"]:
        for target in range(54):
            for mode in PLAN["modes"]:
                events,pool,stop = drive(label,target,mode,first,tuple(range(54)))
                traces.append([label,target,mode,events,stop])
                if mode=="si" and len(pool)>1:
                    events,_,stop = drive(PLAN["rescue"][0],target,mode,None,pool)
                    extra.append([label,target,events,stop])
    return calls,traces,extra


def project(calls):
    # Finite projection only. A separate key is used for every visited state.
    lines = ["reality DynamicPolicy {"]
    for base in range(0,len(calls),24):
        expr = '"unseen"'
        for i in range(base,min(base+24,len(calls))):
            p = calls[i][3]
            value = "ambiguous" if p is None else f"p{p}"
            expr = f'choose((k == "s{i}"), "{value}", {expr})'
        lines.append(f"  reckon step{base}(k : Text) -> Text = {expr}")
        for i in range(base,min(base+24,len(calls))):
            lines.append(f'  facet row.p{i} : Text = step{base}("s{i}")')
    src,code = OUT/"dynamic.rcl",OUT/"dynamic.rbc"
    src.write_text("\n".join(lines+["}",""]),encoding="utf-8",newline="\n")
    subprocess.run([COMPILER,BOOT,src,code],check=True,timeout=90,capture_output=True)
    state = json.loads(subprocess.check_output([VM,code],timeout=60))["state"]
    check(state=={f"row.p{i}":"ambiguous" if row[3] is None else f"p{row[3]}"
                  for i,row in enumerate(calls)},"RCL projection mismatch")
    write_json(OUT/"native.json",state)


def run():
    from .replay import audit
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"A6 seal changed")
    s = Session()
    operators,tapes = predict(s)
    image = build(s)
    calls,traces,extra = evaluate(s,tapes)
    for name,value in dict(operators=operators,tapes=tapes,image=image,calls=calls,traces=traces,
                           extra=extra).items():
        write_json(OUT/f"{name}.json",value)
    project(calls)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["status"],report["budgets"]["3"],report["extra"])


if __name__=="__main__":
    run()

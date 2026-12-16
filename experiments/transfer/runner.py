"""Transfer the SI emitter to exact, partial graph-wave observations."""
from collections import Counter
from functools import cache
import json
import subprocess

from ai_review import COMPILER, BOOT, VM
from experiments.regenerate.learn import SOURCE as GENERATOR
from si.bridge import HERE, read_json, write_json, sha
from si.core import Session
from wave_inversion import build_inverter, catalog, check, emit, inventory, items, linked, replay
from .seal import OUT, PLAN

PIN = "e35d76b2007cf47c8580fac1817f42860161223305feb919d29ff943b238d6fd"
POLICY = HERE/"examples/transfer.si"


def predict(session):
    law = build_inverter(session)
    models, reference, _ = catalog(session,list("abcd"))
    tapes = {row[0]:[] for row in PLAN["train"]+PLAN["test"]}
    operators = []
    for key in sorted(models):
        model = models[key]
        image, _, _ = emit(session,law,model,model[3])
        operators.append([inventory(key),image["imageRoot"]])
        for label,past,now,_ in PLAN["train"]+PLAN["test"]:
            frames = replay(session,image,dict(past=past,now=now,steps=3),reference[key])
            tapes[label].append([v for frame in frames for v in frame["next"]])
    return operators,tapes


def histogram(data, pool, p):
    return Counter(data[i][p] for i in pool).values()


def learn(session, parent, operators, tapes):
    # Only the two training waveforms enter the vote.
    votes = []
    for label,_,_,first in PLAN["train"]:
        data = tapes[label]
        for i,(model,_) in enumerate(operators):
            if model["boundary"] not in PLAN["trainTargets"]:
                continue
            pool = [j for j in range(len(data)) if data[j][first]==data[i][first]]
            if len(pool)>1:
                costs = [min(sum(n*n for n in histogram(data,pool,p))
                             for p in range(offset,offset+4)) for offset in (4,8)]
                votes.append([label,i,costs,PLAN["keys"][costs.index(min(costs))]])
    generator = session.adopt(session.build(GENERATOR.read_text(encoding="utf-8")))
    scores = []
    for key in PLAN["keys"]:
        n = "z"
        for start in range(0,len(votes),24):
            batch = linked([v[3] for v in votes[start:start+24]])
            n = session.run([key,batch,n],"tally")["value"]
        scores.append(["score",key,n])
    session.adopt(parent)
    child = session.extend(generator,"regenerate",[linked(scores)])
    return votes,child


def projection(session):
    action = {k:session.run([k],"revisit")["value"] for k in PLAN["keys"]}
    winner, = [k for k,v in action.items() if v=="measure"]
    source = OUT/"frame.rcl"
    code = OUT/"frame.rbc"
    source.write_text(f'''reality FrameReview {{
  reckon revisit(t : Text) -> Text = choose((t == "{winner}"), "measure", "skip")
  facet row.t2 : Text = revisit("t2")
  facet row.t3 : Text = revisit("t3")
}}
''',encoding="utf-8",newline="\n")
    subprocess.run([COMPILER,BOOT,source,code],check=True,capture_output=True,timeout=60)
    state = json.loads(subprocess.check_output([VM,code],timeout=30))["state"]
    check(state=={"row."+k:v for k,v in action.items()},"RCL projection mismatch")
    write_json(OUT/"native.json",state)
    return winner


def evaluate(session,tapes,modes,preferred=None):
    @cache
    def reduce_pool(rows, reading):
        predictions = linked([["prediction",f"m{i}",value] for i,value in rows])
        value = session.run([reading,predictions],"survivors")["value"]
        return [int(k[1:]) for k in items(value)]

    traces = []
    for label,_,_,first in PLAN["test"]:
        data = tapes[label]
        for target in range(len(data)):
            for mode in modes:
                pool, events = list(range(len(data))), []
                remaining = list(range(12))
                while remaining and len(pool)>1:
                    if not events:
                        p = first
                    elif mode=="minimax":
                        p = min(remaining,key=lambda j:max(histogram(data,pool,j)))
                    elif mode=="parent":
                        p = remaining[0]
                    else:
                        frame = 3 if mode=="late" else int(preferred[1])
                        p = min(remaining,key=lambda j:j//4+1!=frame)
                    remaining.remove(p)
                    reading = data[target][p]
                    pool = reduce_pool(tuple((i,data[i][p]) for i in pool),reading)
                    events.append([p,reading,pool])
                traces.append([label,target,mode,events])
    return traces


def run():
    from .replay import audit
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Invalid plan")
    session = Session()
    operators,tapes = predict(session)
    parent = session.adopt(session.build(POLICY.read_text(encoding="utf-8")))
    votes,child = learn(session,parent,operators,{row[0]:tapes[row[0]] for row in PLAN["train"]})
    winner = projection(session)
    session.adopt(parent)
    before = evaluate(session,tapes,["parent"])
    session.adopt(child)
    trials = evaluate(session,tapes,["child","late","minimax"],winner)
    check(session.rollback()==parent and not session.calls,"Wrong restored version")
    restored = evaluate(session,tapes,["parent"])
    check(before==restored,"Rollback changed predictions")
    for name,data in dict(operators=operators,tapes=tapes,parent=parent,child=child,
                          votes=votes,before=before,trials=trials,restored=restored).items():
        write_json(OUT/f"{name}.json",data)
    report = audit()
    write_json(OUT/"report.json",report)
    print(report["status"],report["votes"],report["budgets"]["3"])


if __name__=="__main__":
    run()

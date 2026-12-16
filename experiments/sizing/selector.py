"""Compile an SI admission table once, then schedule ordered scoring calls."""
from time import perf_counter_ns as clock
from equation_cycle import integer
from four_equations import nat
from si.core import Session
from si.bridge import HERE,sha,read_json,root
from wave_inversion import linked,items,check
from experiments.workload.selector import prepare,batch,old
from .seal import PLAN,OUT

SOURCE = HERE/"examples/sizing.si"
PIN = "a2b6fbc9d2a20ed367e1ff4b4745cca0c4428e3b62d9cc7384f52b68d5dc4e6a"


def compile_table():
    check(read_json(OUT/"seal.json")==PLAN and sha(OUT/"seal.json")==PIN,"Bad protocol")
    check(sha(SOURCE)==PLAN["source"],"Changed rule")
    s = Session()
    image = s.adopt(s.build(SOURCE.read_text(encoding="utf8")))
    cap,limit = PLAN["capacity"],PLAN["maxWeight"]
    r = s.run([nat(cap),nat(limit)],"schedule",fuel=2000000)
    table = []
    for row in reversed(list(items(r["value"]))):
        table.append([None]+[None if x=="cut" else integer(x[1]) for x in reversed(list(items(row)))])
    check(table==[[None]+[i-j if j<=i else None for j in range(1,limit+1)]
                  for i in range(cap+1)],"SI transition drift")
    return table,dict(image=image["imageRoot"],fuel=r["primitiveFuel"],digest=root("a16-table",table))


def cuts(mode,unique,table):
    if mode!="auto":
        size = {"fixed32":32,"fixed64":64}[mode]
        return list(range(size,len(unique),size))+([len(unique)] if unique else [])
    room = PLAN["capacity"]
    unit = PLAN["unit"]
    ends = []
    for i,options in enumerate(unique):
        weight = (sum(1+len(s) for s in options)+unit-1)//unit
        check(1<=weight<=PLAN["maxWeight"],"Uncalibrated request size")
        after = table[room][weight]
        if after is None:
            ends.append(i)
            after = table[PLAN["capacity"]][weight]
        room = after
    if unique:
        ends.append(len(unique))
    return ends


def measure(mode,s,table,args):
    tick = clock()
    s.counts.clear()
    lines,pool,cur,free,left = args
    actions,branches,requests,work,stop = prepare(*args)
    unique = dict.fromkeys(requests)
    grouped = clock()
    ends = cuts(mode,unique,table)
    scheduled = clock()
    ctx = dict(lines=lines,pool=list(pool),cur=cur,free=list(free),left=left)
    state = dict(format="si.a13.decision.v1",image=s.current["imageRoot"],context=ctx,
                 contextRoot=root("a11-input",ctx),actions=actions,jobs=[],history=[],
                 partitions=work,fuel=0,stop=stop)
    encoded = [linked([linked([f"n{x}" for x in sizes]) for sizes in opts]) for opts in unique]
    scores = []
    offset = 0
    for end in ends:
        result = batch.invoke(s,state,"floors",[linked(encoded[offset:end])])
        scores.extend(map(integer,items(result)))
        offset = end
    values = dict(zip(unique,scores,strict=True))
    floors = iter(values[r] for r in requests)
    for k,group,rest,requested in branches:
        floor = next(floors) if requested else 0
        action = actions[k]
        if rest>=2 and floor<len(group):
            action[3].append(len(state["jobs"]))
            state["jobs"].append([action[0],list(group),rest,floor,None])
        else:
            action[2] += floor
    scored = clock()
    batch.assess(s,state)
    ranked = clock()
    final = batch.advance(s,state,PLAN["cap"],state["contextRoot"])
    a,v,stats = batch.summarize(final)
    done = clock()
    timings = [grouped-tick,scheduled-grouped,scored-scheduled,ranked-scored,done-ranked]
    cost = dict(ends=ends,calls=dict(s.counts),fuel=stats.pop("fuel"))
    return [a,v,stats],cost,timings,state,final

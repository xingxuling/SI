"""A16 automatic sizing unchanged. Time from fresh state through result summary."""
from time import perf_counter_ns as clock
from si.bridge import read_json,sha,root
from wave_inversion import check,linked,items
from equation_cycle import integer
from experiments.sizing.selector import batch,old,prepare,cuts,compile_table,measure as original
from experiments.reuse.deep import attach
from experiments.reuse import selector as a17
from .advance import advance
from .rank import SOURCE,attach as rank_attach
from .seal import OUT,PLAN

PIN = "384cf650ad20d4d2dd918f306267e22355ec6f7c35e4c61f57c91c3cdc455973"


def protocol():
    check(read_json(OUT/"seal.json")==PLAN and sha(OUT/"seal.json")==PIN,"Protocol changed")
    check(sha(SOURCE)==PLAN["source"],"Changed deep rules")


def measure(mode,s,deep,table,policy,args):
    if mode=="a17":
        return a17.measure("reuse",s,deep,table,args)
    check(mode in ("fresh","cached"),"Unknown mode")
    tick = clock()
    s.counts.clear()
    lines,pool,cur,free,left = args
    actions,branches,requests,work,stop = prepare(*args)
    unique = dict.fromkeys(requests)
    grouped = clock()
    ends = cuts("auto",unique,table)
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
    timers = {}
    if deep:
        deep.counts.clear()
        attach(state,deep,values)
    rank_attach(state,policy,mode=="cached")
    timers["seed"] = clock()-ranked
    final = advance(s,deep,policy,state,PLAN["cap"],state["contextRoot"],timers)
    a,v,stats = batch.summarize(final)
    done = clock()
    timings = [grouped-tick,scheduled-grouped,scored-scheduled,ranked-scored,done-ranked]
    cost = dict(ends=ends,calls=dict(s.counts),fuel=stats.pop("fuel"))
    if deep:
        cost.update(reuse=final["reuse"],entries=len(final["memo"]),deepCalls=dict(deep.counts))
    cost["comparisons"] = final["comparisons"]
    return [a,v,stats],cost,timings,state,final,timers

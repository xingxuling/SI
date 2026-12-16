"""Apply the A18 compiled ranking policy before the first expansion."""
from time import perf_counter_ns as clock
from si.bridge import read_json,sha,root
from wave_inversion import check,linked,items
from equation_cycle import integer
from experiments.sizing.selector import batch,old,prepare,cuts,compile_table,measure as original
from experiments.reuse.deep import attach
from experiments.rankcache import selector as a18
from experiments.rankcache.advance import advance
from experiments.rankcache.rank import SOURCE,assess,LIMIT
from .seal import OUT,PLAN

PIN = "4cb9000a2c9e4e833b0361826315626c36dfda4bc3ff728eb5466c6beb3cd0b3"


def protocol():
    check(read_json(OUT/"seal.json")==PLAN and sha(OUT/"seal.json")==PIN,"Protocol changed")
    check(sha(SOURCE)==PLAN["source"],"Changed ranking rules")


def first(policy,state):
    check(len(state["context"]["pool"])<=LIMIT,"Outside bounded rank domain")
    actions = state["actions"]
    state.update(comparisons=dict(hits=0,cold=0,invalid=0,swaps=0),lower=None,upper=None)
    if not actions:
        state["decision"] = [state["stop"],0,None,None]
        return
    if state["jobs"]:
        state.update(lower=[None]*(len(actions)-1),upper=[None]*(len(actions)-1))
    state["leader"] = None
    assess(policy,state)
    # Choosing the first leader is not a leader change.
    state["comparisons"]["swaps"] = 0
    if state["decision"][3] is None:
        state.update(lower=None,upper=None)


def measure(mode,s,deep,table,policy,args):
    if mode=="a18":
        return a18.measure("cached",s,deep,table,policy,args)
    check(mode=="a19","Unknown mode")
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
    first(policy,state)
    ranked = clock()
    timers = {}
    if deep:
        deep.counts.clear()
        attach(state,deep,values)
    state.update(format="si.a18.decision.v1",rankImage=policy["digest"])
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

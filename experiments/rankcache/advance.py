"""A17 expansion and logical accounting with isolated A18 rank state."""
from time import perf_counter_ns as clock
from si.bridge import root
from wave_inversion import check
from experiments.reuse.deep import evaluate
from .rank import assess


def advance(s,deep,policy,snapshot,extra,expected_context,timers=None):
    tick = clock()
    check(type(extra) is int and extra>=0,"Invalid quota")
    check(snapshot["image"]==s.current["imageRoot"],"Wrong planner")
    check(snapshot["format"]=="si.a18.decision.v1" and snapshot["rankImage"]==policy["digest"],"Wrong mode")
    ctx = snapshot["context"]
    check(root("a11-input",ctx)==snapshot["contextRoot"]==expected_context,"Wrong context")
    # Context, actions and prior records are read-only. Copy outer vectors
    # and replace every changed record rather than editing any shared list.
    state = dict(snapshot,history=list(snapshot["history"]),jobs=list(snapshot["jobs"]),
                 comparisons=dict(snapshot["comparisons"]))
    for name in ("lower","upper"):
        if snapshot[name] is not None:
            state[name] = list(snapshot[name])
    check(snapshot["deepImage"]==deep.current["imageRoot"],"Wrong deep evaluator")
    state.update(memo=dict(snapshot["memo"]),reuse=dict(snapshot["reuse"]))
    ready = clock()
    evaluation = ranking = 0
    for _ in range(extra):
        a,score,q,i = state["decision"]
        if i is None:
            break
        p,g,left,floor,prior = state["jobs"][i]
        check(p==q and prior is None,"Stale job")
        free = tuple(x for x in ctx["free"] if x!=p)
        exact,fuel,work = evaluate(deep,state,ctx["lines"],g,p//4,free,left)
        check(floor<=exact<=len(g),"Bound violation")
        state["jobs"][i] = [p,g,left,floor,exact]
        state["fuel"] += fuel
        state["partitions"] += work
        state["history"].append([a,score,p,i,exact])
        evaluated = clock()
        assess(policy,state)
        stop = clock()
        evaluation += evaluated-ready
        ranking += stop-evaluated
        ready = stop
    if timers is not None:
        timers.update(copyAndCheck=ready-tick-evaluation-ranking,evaluation=evaluation,ranking=ranking)
    return state

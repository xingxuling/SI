"""Decision-local SI subproblem sharing. Only a scalar continuation score escapes."""
from time import perf_counter_ns as clock
from si.bridge import HERE,sha,root
from si.core import lower,parse
from equation_cycle import integer
from four_equations import nat
from wave_inversion import linked,items,check,compile_source,clauses
from experiments.sizing.selector import batch,prepare,old

SOURCE = HERE/"examples/reuse.si"


def build(s):
    forms = parse(SOURCE.read_text(encoding="utf8"))
    deps = [(batch.SOURCE,{"singles","ceiling"}),(batch.REL,{"add"}),
            (batch.OLD,{"worse","maximum"}),(batch.ANCESTOR,{"compare"})]
    for src,names in deps:
        forms.extend(clauses(src,names))
    return s.adopt(compile_source(s,lower(forms,s.forms),
        {p.name:sha(p) for p in [SOURCE]+[src for src,_ in deps]}))


def signature(options):
    # Each alternative is a partition. Only its sizes enter singles.
    # Max is permutation-invariant and idempotent. Keep multiplicity within a partition.
    return "|".join(",".join(map(str,sizes)) for sizes in sorted({tuple(sorted(o)) for o in options}))


def attach(state,deep,values):
    state.update(format="si.a17.decision.v1",deepImage=deep.current["imageRoot"],
                 memo={},reuse=dict(seed=0,prior=0,local=0,miss=0,duplicates=0))
    if state["decision"][3] is not None:
        for opts,v in values.items():
            check(state["memo"].setdefault(signature(opts),v)==v,"Inconsistent seed")
        state["reuse"]["seed"] = len(state["memo"])


def evaluate(deep,state,lines,group,cur,free,left):
    actions,branches,requests,work,_ = prepare(lines,group,cur,free,left)
    if not actions:
        return 0,0,work
    trees = [(a[1],[]) for a in actions]
    source = iter(requests)
    options = {}
    for k,_,_,requested in branches:
        if requested:
            opts = next(source)
            key = signature(opts)
            options[key] = opts
            trees[k][1].append(key)
    # Deduplicate whole equivalent continuations only for max. A repeated
    # child within one action contributes once per occurrence to its sum.
    program,unseen,visited = [],{},set()
    cache,counts = state["memo"],state["reuse"]
    for hits,children in trees:
        pattern = hits,tuple(sorted(children))
        if pattern in visited:
            counts["duplicates"] += 1
            continue
        visited.add(pattern)
        program.append(["start",nat(hits)])
        for key in children:
            if key in cache:
                counts["prior"] += 1
                program.append(["known",nat(cache[key])])
            elif key in unseen:
                counts["local"] += 1
                program.append(["reuse",nat(len(unseen)-1-unseen[key])])
            else:
                unseen[key] = len(unseen)
                counts["miss"] += 1
                encoded = linked([linked([f"n{x}" for x in sizes]) for sizes in options[key]])
                program.append(["score-new",encoded])
    result = deep.run([linked(program)],"deep",fuel=2000000)
    tag,value,learned = result["value"]
    check(tag=="answer","Bad SI result")
    for key,v in zip(reversed(unseen),items(learned),strict=True):
        cache[key] = integer(v)
    return integer(value),result["primitiveFuel"],work


def advance(s,deep,snapshot,extra,expected_context,timers=None):
    tick = clock()
    check(type(extra) is int and extra>=0,"Invalid quota")
    check(snapshot["image"]==s.current["imageRoot"],"Wrong planner")
    check(snapshot["format"]==("si.a17.decision.v1" if deep else "si.a13.decision.v1"),"Wrong mode")
    ctx = snapshot["context"]
    check(root("a11-input",ctx)==snapshot["contextRoot"]==expected_context,"Wrong context")
    # Context, actions and prior records are read-only. Copy outer vectors
    # and replace every changed record rather than editing any shared list.
    state = dict(snapshot,history=list(snapshot["history"]),rows=list(snapshot["rows"]),
                 jobs=list(snapshot["jobs"]))
    if deep:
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
        if deep:
            exact,fuel,work = evaluate(deep,state,ctx["lines"],g,p//4,free,left)
        else:
            result,fuel,work = batch.choose(s,ctx["lines"],g,p//4,free,left,"two")
            exact = integer(result[2]) if isinstance(result,list) else 0
        check(floor<=exact<=len(g),"Bound violation")
        state["jobs"][i] = [p,g,left,floor,exact]
        state["fuel"] += fuel
        state["partitions"] += work
        state["history"].append([a,score,p,i,exact])
        evaluated = clock()
        batch.assess(s,state)
        stop = clock()
        evaluation += evaluated-ready
        ranking += stop-evaluated
        ready = stop
    if timers is not None:
        timers.update(copyAndCheck=ready-tick-evaluation-ranking,evaluation=evaluation,ranking=ranking)
    return state

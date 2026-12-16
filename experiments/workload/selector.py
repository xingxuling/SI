"""SI computes the workload policy once. Dispatch never reads trial results."""
from si.bridge import HERE,sha,read_json
from time import perf_counter_ns as clock
from equation_cycle import integer
from si.core import Session
from wave_inversion import linked,items,check
from experiments.batch import runner as old
from experiments.batch import selector as batch
from experiments.revalue import selector as full
from .seal import PLAN,OUT

SOURCE = HERE/"examples/route.si"
TRAIN = HERE/"evidence/online/a14"/"measurements.json"
PIN = "24579165169ed94640133f8e5590781b5126fe6707b63e0f59c8b576b8ce8925"
ENGINES = {"full":full,"batch":batch}


def cell(n):
    return n if n<2 else 2 if n<5 else 3


def learn():
    check(sha(OUT/"seal.json")==PIN and read_json(OUT/"seal.json")==PLAN,"Plan changed")
    check(sha(TRAIN)==PLAN["training"] and sha(SOURCE)==PLAN["source"],"Training drift")
    counts = [[0,0] for _ in range(4)]
    for row in read_json(TRAIN)["rows"]:
        n = row["metrics"]["full"]["calls"].get("ceiling",0)
        times = row["ns"]
        counts[cell(n)][int(sum(times["batch"])<=sum(times["full"]))] += 1
    s = Session()
    image = s.adopt(s.build(SOURCE.read_text(encoding="utf8")))
    votes = linked([["cell",linked(["vote"]*f),linked(["vote"]*b)] for f,b in counts])
    receipt = s.run([votes],"policy")
    routes = list(items(receipt["value"]))
    check(routes==["full" if f>b else "batch" for f,b in counts],"SI policy drift")
    return dict(routes=routes,counts=counts,image=image["imageRoot"],fuel=receipt["primitiveFuel"])


def route(policy,requests):
    return policy["routes"][cell(requests)]


def resume(sessions,policy,snap,key,extra):
    # Keep the original engine. Do not reroute a partially solved decision.
    label = {"si.a11.decision.v1":"full","si.a13.decision.v1":"batch"}.get(snap["format"])
    check(label is not None,"Unknown planner")
    return ENGINES[label].advance(sessions[label],snap,extra,key)


def prepare(lines,pool,cur,free,left):
    """Prepare the same groups once for routing and SI execution."""
    actions,branches,requests = [],[],[]
    work = 0
    stop = "ambiguous"
    for p in sorted(free,key=lambda x:(x//4!=cur,x)):
        groups = batch.partitions(lines,pool,p)
        if len(groups)==1:
            continue
        stop = "budget"
        rest = left-1-2*(p//4!=cur)
        if rest<0:
            continue
        hits = sum(len(g)==1 for g in groups)
        k = len(actions)
        actions.append([p,hits,hits,[]])
        follow = [q for q in free if q!=p and 1+2*(q//4!=p//4)<=rest]
        for group in groups:
            if len(group)==1:
                continue
            branches.append((k,group,rest,bool(follow)))
            if follow:
                work += len(follow)
                # ceiling is max over alternatives, so exact duplicates are idempotent.
                options = (tuple(map(len,batch.partitions(lines,group,q))) for q in follow)
                requests.append(tuple(dict.fromkeys(options)))
    return actions,branches,requests,work,stop


def launch(sessions,policy,args,adaptive=True):
    start = clock()
    actions,branches,requests,work,stop = prepare(*args)
    grouped = clock()
    n = len(requests)
    label = route(policy,n) if adaptive else "batch"
    chosen = clock()
    s = sessions[label]
    module = ENGINES[label]
    s.counts.clear()
    lines,pool,cur,free,left = args
    ctx = dict(lines=lines,pool=list(pool),cur=cur,free=list(free),left=left)
    state = dict(format="si.a11.decision.v1" if label=="full" else "si.a13.decision.v1",
                 image=s.current["imageRoot"],context=ctx,contextRoot=batch.root("a11-input",ctx),
                 actions=actions,jobs=[],history=[],partitions=work,fuel=0,stop=stop)
    unique = dict.fromkeys(requests)
    encoded = [linked([linked([f"n{x}" for x in sizes]) for sizes in opts]) for opts in unique]
    if label=="batch":
        scores = []
        for i in range(0,len(encoded),32):
            result = batch.invoke(s,state,"floors",[linked(encoded[i:i+32])])
            scores.extend(map(integer,items(result)))
    else:
        scores = [integer(full.invoke(s,state,"ceiling",[opts])) for opts in encoded]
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
    module.assess(s,state)
    return label,state,dict(requests=n,distinct=len(unique),partitions=work),grouped-start,chosen-grouped

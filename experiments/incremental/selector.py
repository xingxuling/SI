"""Decision-local, resumable branch search. No ground truth enters a checkpoint."""
from copy import deepcopy
from equation_cycle import integer
from four_equations import nat
from si.bridge import HERE,sha,root
from si.core import lower,parse
from experiments.revalue import selector as full
from wave_inversion import items,linked,compile_source,clauses,check
from experiments.allocation.selector import (SOURCE,DEPTH,REL,OLD,ANCESTOR,FILTER,RULE,
                                             decide as static, choose, partitions)

DELTA = HERE/"examples/incremental.si"
LIVE = HERE/"examples/revalue.si"


def build(s):
    forms = parse(DELTA.read_text(encoding="utf-8"))
    for src in (LIVE,RULE,DEPTH,SOURCE):
        forms.extend(parse(src.read_text(encoding="utf-8"))[2:])
    for src,names in ((REL,{"add"}),(OLD,{"worse","maximum"}),(ANCESTOR,{"compare"}),(FILTER,{"survivors"})):
        forms.extend(clauses(src,names))
    return s.adopt(compile_source(s,lower(forms,s.forms),
        {p.name:sha(p) for p in (DELTA,LIVE,RULE,DEPTH,SOURCE,REL,OLD,ANCESTOR,FILTER)}))


def invoke(s,state,entry,args):
    result = s.run(args,entry,fuel=2000000)
    state["fuel"] += result["primitiveFuel"]
    return result["value"]


def begin(s,lines,pool,cur,free,left):
    context = dict(lines=lines,pool=list(pool),cur=cur,free=list(free),left=left)
    state = dict(format="si.a12.decision.v1",image=s.current["imageRoot"],context=context,
                 contextRoot=root("a11-input",context),actions=[],jobs=[],history=[],
                 partitions=0,fuel=0,stop="ambiguous")
    for p in sorted(free,key=lambda x:(x//4!=cur,x)):
        groups = partitions(lines,pool,p)
        if len(groups)==1:
            continue
        state["stop"] = "budget"
        rest = left-1-2*(p//4!=cur)
        if rest<0:
            continue
        hits = sum(len(g)==1 for g in groups)
        base = hits
        ids = []
        for group in groups:
            if len(group)==1:
                continue
            options = []
            for q in free:
                if p!=q and 1+2*(q//4!=p//4)<=rest:
                    state["partitions"] += 1
                    options.append(linked([f"n{len(g)}" for g in partitions(lines,group,q)]))
            floor = integer(invoke(s,state,"ceiling",[linked(options)])) if options else 0
            if rest>=2 and floor<len(group):
                ids.append(len(state["jobs"]))
                state["jobs"].append([p,list(group),rest,floor,None])
            else:
                base += floor
        state["actions"].append([p,hits,base,ids])
    assess(s,state)
    return state


def assess(s,state):
    actions = state["actions"]
    if not actions:
        state["decision"] = [state["stop"],0,None,None]
        return
    jobs = state["jobs"]
    # Lower bounds never decrease, so only the updated action can dethrone the leader.
    if not state["history"]:
        bounds = [[base+sum(jobs[i][3] for i in ids),base+sum(len(jobs[i][1]) for i in ids)]
                  for _,_,base,ids in actions]
        size = 1 << (len(actions)-1).bit_length()
        state.update(bounds=bounds,tree=[None]*(2*size),queues=[None]*len(actions),
                     memo={},updates=0,duels=0)
        dirty = set(range(len(actions)))
    else:
        bounds = state["bounds"]
        _,_,p,i,value = state["history"][-1]
        k = next(j for j,a in enumerate(actions) if a[0]==p)
        bounds[k][0] += value-jobs[i][3]
        bounds[k][1] += value-len(jobs[i][1])
        dirty = {k}
    tree = state["tree"]
    size = len(tree)//2

    def duel(a,b):
        if a is None or b is None:
            return b if a is None else a
        state["duels"] += 1
        args = [a[1],actions[a[0]][1],b[1],actions[b[0]][1]]
        key = ",".join(map(str,args))
        if key not in state["memo"]:
            state["memo"][key] = invoke(s,state,"duel",list(map(nat,args)))
        return a if state["memo"][key]=="left" else b

    old = state.get("best")
    best = old
    for j in sorted(dirty):
        candidate = [j,bounds[j][0]]
        if best is None or best[0]==j:
            best = candidate
        else:
            best = duel(*sorted([candidate,best]))
    state["best"] = best
    leader,score = best
    # A positive incumbent competes at its floor. Restore a displaced incumbent.
    if old and old[0]!=leader:
        dirty.add(old[0])
    nodes = set()
    for j in dirty:
        leaf = [j,bounds[j][0 if j==leader and score else 1]]
        if tree[size+j]!=leaf:
            state["updates"] += 1
            tree[size+j] = leaf
            nodes.add((size+j)//2)
    while nodes and 0 not in nodes:
        parents = set()
        for node in sorted(nodes):
            top = duel(tree[node*2],tree[node*2+1])
            if top!=tree[node]:
                tree[node] = top
                parents.add(node//2)
        nodes = parents
    q,upper = tree[1]
    p = actions[leader][0]
    challenger = actions[q][0]
    if invoke(s,state,"verdict",[f"p{p}",nat(score),f"p{challenger}",nat(upper)])=="done":
        state["decision"] = [p if score else "abstain",score,None,None]
        return
    if state["queues"][q] is None:
        todo = [["job",f"j{i}",nat(len(jobs[i][1])),nat(jobs[i][3])] for i in actions[q][3]]
        queue = invoke(s,state,"queue",["gain",linked(todo)])
        state["queues"][q] = [int(t[1][1:]) for t in items(queue)][::-1]
    state["decision"] = [p if score else "pending",score,challenger,state["queues"][q].pop()]


def advance(s,snapshot,extra,expected_context):
    check(type(extra) is int and extra>=0,"Invalid additional quota")
    check(snapshot["format"]=="si.a12.decision.v1" and snapshot["image"]==s.current["imageRoot"],
          "Wrong planner")
    state = deepcopy(snapshot)
    ctx = state["context"]
    check(root("a11-input",ctx)==state["contextRoot"]==expected_context,"Wrong decision context")
    for _ in range(extra):
        action,score,challenger,i = state["decision"]
        if i is None:
            break
        p,group,rest,floor,prior = state["jobs"][i]
        check(prior is None and challenger==p,"Duplicate expansion or wrong action")
        result,fuel,work = choose(s,ctx["lines"],group,p//4,tuple(q for q in ctx["free"] if q!=p),rest,"two")
        exact = integer(result[2]) if isinstance(result,list) else 0
        check(floor<=exact<=len(group),"Bound violation")
        state["jobs"][i][4] = exact
        state["fuel"] += fuel
        state["partitions"] += work
        state["history"].append([action,score,p,i,exact])
        assess(s,state)
    return state


def summarize(state):
    action,score,_,next_id = state["decision"]
    unspent = [i for i,j in enumerate(state["jobs"]) if j[4] is None]
    return action,score,dict(updates=state.get("updates",0),duels=state.get("duels",0),fuel=state["fuel"],partitions=state["partitions"],
        expanded=len(state["history"]),eligible=len(state["jobs"]),history=state["history"],
        pending=unspent if next_id is not None else [],pruned=[] if next_id is not None else unspent,
        next=next_id,contextRoot=state["contextRoot"])


def decide(s,lines,mode,pool,cur,free,left):
    if not mode.startswith("delta"):
        return full.decide(s,lines,mode,pool,cur,free,left)
    state = begin(s,lines,pool,cur,free,left)
    return summarize(advance(s,state,int(mode[5:]),state["contextRoot"]))

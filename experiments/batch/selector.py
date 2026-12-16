"""Decision-local, resumable branch search. No ground truth enters a checkpoint."""
from copy import deepcopy
from equation_cycle import integer
from four_equations import nat
from si.bridge import HERE,sha,root
from si.core import lower,parse
from wave_inversion import items,linked,compile_source,clauses,check
from experiments.allocation.selector import (SOURCE,DEPTH,REL,OLD,ANCESTOR,FILTER,RULE,
                                             decide as static, choose, partitions)

BATCH = HERE/"examples/batch.si"
LIVE = HERE/"examples/revalue.si"


def build(s):
    forms = parse(BATCH.read_text(encoding="utf-8"))
    for src in (LIVE,RULE,DEPTH,SOURCE):
        forms.extend(parse(src.read_text(encoding="utf-8"))[2:])
    for src,names in ((REL,{"add"}),(OLD,{"worse","maximum"}),(ANCESTOR,{"compare"}),(FILTER,{"survivors"})):
        forms.extend(clauses(src,names))
    return s.adopt(compile_source(s,lower(forms,s.forms),
        {p.name:sha(p) for p in (BATCH,LIVE,RULE,DEPTH,SOURCE,REL,OLD,ANCESTOR,FILTER)}))


def invoke(s,state,entry,args):
    result = s.run(args,entry,fuel=2000000)
    state["fuel"] += result["primitiveFuel"]
    return result["value"]


def begin(s,lines,pool,cur,free,left):
    context = dict(lines=lines,pool=list(pool),cur=cur,free=list(free),left=left)
    state = dict(format="si.a13.decision.v1",image=s.current["imageRoot"],context=context,
                 contextRoot=root("a11-input",context),actions=[],jobs=[],history=[],
                 partitions=0,fuel=0,stop="ambiguous")
    branches,requests = [],[]
    for p in sorted(free,key=lambda x:(x//4!=cur,x)):
        groups = partitions(lines,pool,p)
        if len(groups)==1:
            continue
        state["stop"] = "budget"
        rest = left-1-2*(p//4!=cur)
        if rest<0:
            continue
        hits = sum(len(g)==1 for g in groups)
        k = len(state["actions"])
        state["actions"].append([p,hits,hits,[]])
        for group in groups:
            if len(group)==1:
                continue
            options = []
            for q in free:
                if p!=q and 1+2*(q//4!=p//4)<=rest:
                    state["partitions"] += 1
                    options.append(linked([f"n{len(g)}" for g in partitions(lines,group,q)]))
            branches.append((k,group,rest,bool(options)))
            if options:
                requests.append(linked(options))
    # Cap the input list depth on the inherited RL backend.
    floors = []
    for start in range(0,len(requests),32):
        block = linked(requests[start:start+32])
        floors.extend(map(integer,items(invoke(s,state,"floors",[block]))))
    check(len(floors)==len(requests),"Missing ceiling")
    scores = iter(floors)
    for k,group,rest,requested in branches:
        floor = next(scores) if requested else 0
        action = state["actions"][k]
        if rest>=2 and floor<len(group):
            action[3].append(len(state["jobs"]))
            state["jobs"].append([action[0],list(group),rest,floor,None])
        else:
            action[2] += floor
    assess(s,state)
    return state


def assess(s,state):
    rows = state.setdefault("rows", [None]*len(state["actions"]))
    changed = []
    updated = state["history"][-1][2] if state["history"] else None
    for k,(p,hits,base,ids) in enumerate(state["actions"]):
        if updated is not None and p!=updated:
            if p==state["leader"]:
                changed.append(rows[k])
            continue
        lo = hi = base
        jobs = []
        for i in ids:
            _,group,_,floor,value = state["jobs"][i]
            if value is None:
                lo += floor
                hi += len(group)
                jobs.append(["job",f"j{i}",nat(len(group)),nat(floor)])
            else:
                lo += value
                hi += value
        rows[k] = ["row",f"p{p}",nat(lo),nat(hi),nat(hits),linked(jobs)]
        changed.append(rows[k])
    if not rows:
        state["decision"] = [state["stop"],0,None,None]
        return
    out = invoke(s,state,"rerank",["initial" if updated is None else linked(changed),linked(rows)])
    leader,score = int(out[1][1:]),integer(out[2])
    state["leader"] = leader
    if out[0]=="done":
        state["decision"] = [leader if score else "abstain",score,None,None]
    else:
        check(out[0]=="next","Invalid SI instruction")
        state["decision"] = [leader if score else "pending",score,int(out[3][1:]),int(out[4][1:])]


def advance(s,snapshot,extra,expected_context):
    check(type(extra) is int and extra>=0,"Invalid additional quota")
    check(snapshot["format"]=="si.a13.decision.v1" and snapshot["image"]==s.current["imageRoot"],
          "Wrong planner")
    # Rows are immutable terms. Only replace touched entries in the local list.
    state = deepcopy(snapshot,{id(snapshot["rows"]):list(snapshot["rows"])})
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
    return action,score,dict(fuel=state["fuel"],partitions=state["partitions"],
        expanded=len(state["history"]),eligible=len(state["jobs"]),history=state["history"],
        pending=unspent if next_id is not None else [],pruned=[] if next_id is not None else unspent,
        next=next_id,contextRoot=state["contextRoot"])

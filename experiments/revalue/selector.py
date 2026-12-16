"""Decision-local, resumable branch search. No ground truth enters a checkpoint."""
from copy import deepcopy
from equation_cycle import integer
from four_equations import nat
from si.bridge import HERE,sha,root
from si.core import lower,parse
from wave_inversion import linked,compile_source,clauses,check
from experiments.allocation.selector import (SOURCE,DEPTH,REL,OLD,ANCESTOR,FILTER,RULE,
                                             decide as static, choose, partitions)

LIVE = HERE/"examples/revalue.si"


def build(s):
    forms = parse(LIVE.read_text(encoding="utf-8"))
    for src in (RULE,DEPTH,SOURCE):
        forms.extend(parse(src.read_text(encoding="utf-8"))[2:])
    for src,names in ((REL,{"add"}),(OLD,{"worse","maximum"}),(ANCESTOR,{"compare"}),(FILTER,{"survivors"})):
        forms.extend(clauses(src,names))
    return s.adopt(compile_source(s,lower(forms,s.forms),
        {p.name:sha(p) for p in (LIVE,RULE,DEPTH,SOURCE,REL,OLD,ANCESTOR,FILTER)}))


def invoke(s,state,entry,args):
    result = s.run(args,entry,fuel=2000000)
    state["fuel"] += result["primitiveFuel"]
    return result["value"]


def begin(s,lines,pool,cur,free,left):
    context = dict(lines=lines,pool=list(pool),cur=cur,free=list(free),left=left)
    state = dict(format="si.a11.decision.v1",image=s.current["imageRoot"],context=context,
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
    rows = []
    for p,hits,base,ids in state["actions"]:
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
        rows.append(["row",f"p{p}",nat(lo),nat(hi),nat(hits),linked(jobs)])
    if not rows:
        state["decision"] = [state["stop"],0,None,None]
        return
    out = invoke(s,state,"reassess",[linked(rows)])
    leader,score = int(out[1][1:]),integer(out[2])
    if out[0]=="done":
        state["decision"] = [leader if score else "abstain",score,None,None]
    else:
        check(out[0]=="next","Invalid SI instruction")
        state["decision"] = [leader if score else "pending",score,int(out[3][1:]),int(out[4][1:])]


def advance(s,snapshot,extra,expected_context):
    check(type(extra) is int and extra>=0,"Invalid additional quota")
    check(snapshot["format"]=="si.a11.decision.v1" and snapshot["image"]==s.current["imageRoot"],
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
    return action,score,dict(fuel=state["fuel"],partitions=state["partitions"],
        expanded=len(state["history"]),eligible=len(state["jobs"]),history=state["history"],
        pending=unspent if next_id is not None else [],pruned=[] if next_id is not None else unspent,
        next=next_id,contextRoot=state["contextRoot"])


def decide(s,lines,mode,pool,cur,free,left):
    if not mode.startswith("live"):
        return static(s,lines,mode,pool,cur,free,left)
    state = begin(s,lines,pool,cur,free,left)
    return summarize(advance(s,state,int(mode[4:]),state["contextRoot"]))

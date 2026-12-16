"""Branch-level SI scheduling. Expansion only occurs after the SI allocation."""
from si.bridge import HERE,sha
from si.core import lower,parse
from equation_cycle import integer
from four_equations import nat
from wave_inversion import linked,items,compile_source,clauses,check
from experiments.depth.selector import (SOURCE,DEPTH,REL,OLD,ANCESTOR,FILTER,
                                        decide as whole, choose, partitions)

RULE = HERE/"examples/allocation.si"


def build(s):
    forms = parse(RULE.read_text(encoding="utf-8"))
    for src in (DEPTH,SOURCE):
        forms.extend(parse(src.read_text(encoding="utf-8"))[2:])
    for src,names in ((REL,{"add"}),(OLD,{"worse","maximum"}),(ANCESTOR,{"compare"}),(FILTER,{"survivors"})):
        forms.extend(clauses(src,names))
    return s.adopt(compile_source(s,lower(forms,s.forms),
        {p.name:sha(p) for p in (RULE,DEPTH,SOURCE,REL,OLD,ANCESTOR,FILTER)}))


def decide(s,lines,mode,pool,cur,free,left):
    if mode.startswith("cap") or mode=="three":
        return whole(s,lines,mode,pool,cur,free,left)
    method = "gain" if mode.startswith("gain") else "order"
    cap = int(mode[len(method):])
    stats = dict(fuel=0,eligible=0,expanded=0,partitions=0,jobs=[],selected=[],pending=[])
    def invoke(entry,args):
        result = s.run(args,entry,fuel=2000000)
        stats["fuel"] += result["primitiveFuel"]
        return result["value"]

    actions,jobs,refs = [],[],[]
    possible = False
    for p in sorted(free,key=lambda x:(x//4!=cur,x)):
        groups = partitions(lines,pool,p)
        if len(groups)==1:
            continue
        possible = True
        rest = left-1-2*(p//4!=cur)
        if rest<0:
            continue
        children = []
        for group in groups:
            if len(group)==1:
                children.append("solved")
                continue
            options = []
            for q in free:
                if p!=q and 1+2*(q//4!=p//4)<=rest:
                    stats["partitions"] += 1
                    sizes = partitions(lines,group,q)
                    options.append(linked([f"n{len(part)}" for part in sizes]))
            floor = invoke("ceiling",[linked(options)]) if options else "z"
            child = ["future",floor]
            children.append(child)
            if rest>=2:
                jobs.append(["job",f"j{len(refs)}",nat(len(group)),floor])
                refs.append((p,group,rest,child))
                stats["jobs"].append([p,group[0],len(group),integer(floor)])
        actions.append((p,children))
    if not actions:
        return ("budget" if possible else "ambiguous"),0,stats
    stats["eligible"] = len(jobs)
    plan = invoke("allocate",[method,nat(cap),linked(jobs)])
    for status,key in items(plan):
        i = int(key[1:])
        if status=="pending":
            stats["pending"].append(i)
            continue
        check(status=="expand" and stats["expanded"]<cap,"Bad allocation")
        p,group,rest,child = refs[i]
        pick,fuel,work = choose(s,lines,group,p//4,tuple(q for q in free if q!=p),rest,"two")
        stats["expanded"] += 1
        stats["selected"].append(i)
        stats["fuel"] += fuel
        stats["partitions"] += work
        child[1] = pick[2] if isinstance(pick,list) else "z"
        check(stats["jobs"][i][3]<=integer(child[1])<=len(group),"Bound violated")
    tree = linked([["action",f"p{p}",linked(children)] for p,children in actions])
    pick = invoke("deeper",[tree])
    result = invoke("conclude",[pick,"pending" if stats["pending"] else "complete"])
    return (result if result in ("abstain","pending") else int(result[1:])),integer(pick[2]),stats

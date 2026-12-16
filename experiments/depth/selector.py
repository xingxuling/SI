"""Cost-gated horizon extension; use the A8 SI planner for continuation scores."""
from equation_cycle import integer
from four_equations import nat
from si.bridge import HERE,sha
from si.core import lower,parse
from wave_inversion import clauses,compile_source,linked
from experiments.horizon.selector import SOURCE,REL,ANCESTOR,FILTER,OLD,choose,partitions
from .seal import PLAN

DEPTH = HERE/"examples/depth.si"


def build(s):
    forms = parse(DEPTH.read_text(encoding="utf-8"))
    forms.extend(parse(SOURCE.read_text(encoding="utf-8"))[2:])
    forms.extend(clauses(REL,{"add"}))
    forms.extend(clauses(OLD,{"worse","maximum"}))
    forms.extend(clauses(ANCESTOR,{"compare"}))
    forms.extend(clauses(FILTER,{"survivors"}))
    return s.adopt(compile_source(s,lower(forms,s.forms),
                                  {p.name:sha(p) for p in (DEPTH,SOURCE,REL,ANCESTOR,FILTER,OLD)}))


def decide(s,lines,mode,pool,cur,free,left):
    costs = dict(fuel=0,eligible=0,expanded=0,partitions=0,depth=2)
    def invoke(entry,args):
        receipt = s.run(args,entry,fuel=2000000)
        costs["fuel"] += receipt["primitiveFuel"]
        return receipt["value"]

    def plan(group,current,available,budget):
        pick,fuel,work = choose(s,lines,group,current,available,budget,"two")
        costs["fuel"] += fuel
        costs["partitions"] += work
        return pick

    # Preflight depends on legal moves and group sizes only, never a hidden target.
    options = []
    splits = False
    for p in sorted(free,key=lambda x:(x//4!=cur,x)):
        groups = partitions(lines,pool,p)
        if len(groups)==1:
            continue
        splits = True
        rest = left-1-2*(p//4!=cur)
        if rest>=0:
            options.append((p,groups,rest))
            if rest>=2:
                costs["eligible"] += sum(len(g)>1 for g in groups)
    if not options:
        return ("budget" if splits else "ambiguous"),0,costs
    deep = mode=="three"
    if not deep:
        pick = plan(pool,cur,free,left)
        if mode in PLAN["caps"]:
            cap = PLAN["caps"][mode]
            required = min(costs["eligible"],cap+1)
            deep = invoke("deepen",[nat(len(pool)),pick[2],nat(required),nat(cap)])=="deep"
    if deep:
        costs["depth"] = 3
        candidates = []
        for p,groups,rest in options:
            children = []
            for g in groups:
                if len(g)==1:
                    children.append("solved")
                    continue
                if rest>=2:
                    costs["expanded"] += 1
                child = plan(g,p//4,tuple(q for q in free if q!=p),rest) if rest else None
                children.append(["future",child[2] if isinstance(child,list) else "z"])
            candidates.append(["action",f"p{p}",linked(children)])
        pick = invoke("deeper",[linked(candidates)])
    result = pick[1] if mode=="two" else invoke("finish",[pick])
    return (result if result=="abstain" else int(result[1:])),integer(pick[2]),costs

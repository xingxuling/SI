"""The host enumerates legal partitions. SI scores and chooses the action."""
from collections import defaultdict
from si.bridge import HERE,sha
from si.core import lower,parse
from wave_inversion import clauses,compile_source,linked
from experiments.design.selector import OLD,ANCESTOR,FILTER,DESIGN,RULE,select

SOURCE = HERE/"examples/horizon.si"
REL = HERE/"examples/relations.si"


def build(session):
    forms = parse(SOURCE.read_text(encoding="utf-8"))
    forms.extend(parse(DESIGN.read_text(encoding="utf-8"))[2:])
    forms.extend(clauses(REL,{"add"}))
    forms.extend(clauses(RULE,{"bins","bump","score"}))
    forms.extend(clauses(OLD,{"worse","maximum","select-probe","prefer-small","smaller-of"}))
    forms.extend(clauses(ANCESTOR,{"compare"}))
    forms.extend(clauses(FILTER,{"survivors"}))
    source = lower(forms,session.forms)
    return session.adopt(compile_source(session,source,{p.name:sha(p) for p in
                                                        (SOURCE,DESIGN,RULE,OLD,FILTER,ANCESTOR,REL)}))


def partitions(lines,pool,p):
    bins = defaultdict(list)
    for i in pool:
        bins[lines[i][p]].append(i)
    return list(bins.values())


def choose(session,lines,pool,current,available,left,mode):
    if mode=="rate":
        value,fuel = select(session,lines,pool,available,current,left)
        return value,fuel,0
    actions = []
    expanded = 0
    possible = False
    for p in sorted(available,key=lambda x:(x//4!=current,x)):
        groups = partitions(lines,pool,p)
        if len(groups)==1:
            continue
        possible = True
        rest = left-1-2*(p//4!=current)
        if rest<0:
            continue
        outcomes = []
        for group in groups:
            if len(group)==1:
                outcomes.append("solved")
                continue
            options = []
            if mode=="two":
                for q in available:
                    if p!=q and 1+2*(q//4!=p//4)<=rest:
                        expanded += 1
                        sizes = partitions(lines,group,q)
                        options.append(linked([f"n{len(bucket)}" for bucket in sizes]))
            outcomes.append(["branch",linked(options)])
        actions.append(["action",f"p{p}",linked(outcomes)])
    if not actions:
        return ("budget" if possible else "ambiguous"),0,expanded
    result = session.run([linked(actions)],"plan",fuel=2_000_000)
    return result["value"],result["primitiveFuel"],expanded

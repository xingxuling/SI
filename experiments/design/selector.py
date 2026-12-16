"""SI owns comparison, affordability and the decision to change excitation."""
from si.bridge import HERE, sha
from si.core import lower, parse
from four_equations import nat
from wave_inversion import linked, clauses, compile_source
from experiments.dynamic.selector import RULE, OLD, FILTER, ANCESTOR

DESIGN = HERE/"examples/design.si"


def build(session):
    forms = parse(DESIGN.read_text(encoding="utf-8"))
    forms.extend(clauses(RULE,{"bins","bump","score"}))
    forms.extend(clauses(OLD,{"worse","maximum","select-probe","prefer-small","smaller-of"}))
    forms.extend(clauses(ANCESTOR,{"compare"}))
    forms.extend(clauses(FILTER,{"survivors"}))
    source = lower(forms,session.forms)
    return session.adopt(compile_source(session,source,{p.name:sha(p) for p in (DESIGN,RULE,OLD,FILTER,ANCESTOR)}))


def select(session,lines,pool,remaining,current,budget):
    def columns(switch):
        return linked([["probe",f"p{p}",linked([lines[i][p] for i in pool])]
                       for p in remaining if (p//4!=current)==switch])
    result = session.run([nat(len(pool)),nat(budget),columns(False),columns(True)],
                         "design",fuel=2_000_000)
    return result["value"],result["primitiveFuel"]

"""Compose existing SI minimax rules with an unbounded-key histogram."""
from equation_cycle import integer
from four_equations import nat
from si.bridge import HERE, sha
from si.core import lower, parse
from wave_inversion import ANCESTOR, clauses, compile_source, linked, check

RULE = HERE/"examples/dynamic.si"
OLD = HERE/"examples/evolve15.si"
FILTER = HERE/"examples/transfer.si"


def build(session):
    forms = parse(RULE.read_text(encoding="utf-8"))
    forms.extend(clauses(ANCESTOR,{"compare"}))
    forms.extend(clauses(OLD,{"worse","maximum","select-probe","prefer-small","smaller-of"}))
    forms.extend(clauses(FILTER,{"survivors"}))
    source = lower(forms,session.forms)
    return session.adopt(compile_source(session,source,{p.name:sha(p) for p in (RULE,OLD,ANCESTOR,FILTER)}))


def choose(session, lines, pool, positions):
    check(pool and positions, "No open decision")
    columns = linked([["probe",f"p{p}",linked([lines[i][p] for i in pool])] for p in positions])
    receipt = session.run([nat(len(pool)),columns],"next-reading",fuel=2_000_000)
    value = receipt["value"]
    check(value[0] in ("ask","ambiguous"),"Unexpected selector result")
    return [int(value[1][1:]) if value[0]=="ask" else None,integer(value[-1]),receipt["primitiveFuel"]]

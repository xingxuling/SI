"""Compile the finite SI retention priorities offline, verify all bands."""
from itertools import product
from time import perf_counter_ns
from si.bridge import HERE, sha, write_json
from si.core import Session, parse, lower
from wave_inversion import linked, items, compile_source, check
from equation_cycle import integer
from four_equations import nat

SOURCE = HERE/"examples/retention.si"
OUT = HERE/"evidence/online/a24"
TABLE = OUT/"prices.json"


def build():
    tick = perf_counter_ns()
    session = Session()
    program = lower(parse(SOURCE.read_text(encoding="utf8")),session.forms)
    image = session.adopt(compile_source(session,program,{SOURCE.name:sha(SOURCE)}))
    cases = list(product(range(13),range(4),range(8)))
    prices = []
    for i in range(0,len(cases),24):
        args = linked([["sample",nat(f),nat(h),nat(b)] for f,h,b in cases[i:i+24]])
        result = session.run([args],"prices",fuel=2000000)
        prices.extend(map(integer,items(result["value"])))
    check(prices==[max(0,2*f+h-b) for f,h,b in cases],"SI price mismatch")
    OUT.mkdir(parents=True,exist_ok=True)
    write_json(TABLE,dict(image=image["imageRoot"],source=sha(SOURCE),prices=prices))
    print(sha(TABLE),perf_counter_ns()-tick)


if __name__=="__main__":
    build()

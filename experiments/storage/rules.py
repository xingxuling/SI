"""Exhaust the finite SI storage choices once before deployment."""
from itertools import product
from time import perf_counter_ns as clock
from si.bridge import HERE,sha,write_json
from si.core import Session,parse,lower
from wave_inversion import compile_source,check

SOURCE = HERE/"examples/storage.si"
OUT = HERE/"evidence/online/a25"
FILE = OUT/"choices.json"


def expected(role,cost,size,pressure):
    if role=="victim":
        return "recompute" if cost=="lower" else "evict"
    if role=="value" and pressure=="full":
        if cost=="cheap":
            return "recompute"
        if size=="medium":
            return "zip"
    return "zip" if size=="large" else "raw"


def build():
    tick = clock()
    s = Session()
    forms = lower(parse(SOURCE.read_text(encoding="utf8")),s.forms)
    image = s.adopt(compile_source(s,forms,{SOURCE.name:sha(SOURCE)}))
    choices = {}
    for role,costs in (("key",["unknown"]),("value",["cheap","costly"]),("victim",["lower","other"])):
        for args in product([role],costs,["small","medium","large"],["open","full"]):
            action = s.run(list(args),"choose")["value"]
            check(action==expected(*args),"SI choice drift")
            choices["/".join(args)] = action
    OUT.mkdir(exist_ok=True,parents=True)
    write_json(FILE,dict(source=sha(SOURCE),image=image["imageRoot"],choices=choices))
    print(sha(FILE),clock()-tick)


if __name__=="__main__":
    build()

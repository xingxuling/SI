"""Build a trusted finite update law. Learned states are never serialized here."""
from itertools import product
from time import perf_counter_ns as clock
from si.bridge import HERE,sha,write_json
from si.core import Session,parse,lower
from wave_inversion import compile_source,check

SOURCE = HERE/"examples/feedback.si"
OUT = HERE/"evidence/online/a26"
FILE = OUT/"updates.json"
STATES = ("discount","neutral","protect")
EVENTS = ("loss","flat","gain","windfall","price")


def expected(state,event):
    i = STATES.index(state)
    if event=="price":
        return ("reduce","same","raise")[i]
    return STATES[max(0,min(2,i+dict(loss=-1,flat=0,gain=1,windfall=2)[event]))]


def build():
    tick = clock()
    s = Session()
    forms = lower(parse(SOURCE.read_text(encoding="utf8")),s.forms)
    image = s.adopt(compile_source(s,forms,{SOURCE.name:sha(SOURCE)}))
    table = {}
    for state,event in product(STATES,EVENTS):
        action = s.run([state,event],"revise")["value"]
        check(action==expected(state,event),"SI transition mismatch")
        table[state+"/"+event] = action
    OUT.mkdir(exist_ok=True,parents=True)
    write_json(FILE,dict(source=sha(SOURCE),image=image["imageRoot"],updates=table))
    print(sha(FILE),clock()-tick)


if __name__=="__main__":
    build()

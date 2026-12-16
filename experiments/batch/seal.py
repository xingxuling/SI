"""A13 matched decision benchmark, fixed before timing."""
from si.bridge import HERE,write_json,sha

OUT = HERE/"evidence/online/a13"
PLAN = dict(waves={"offset":[[1,0,0,1],[0,0,0,0]],
                   "pulse":[[0,1,0,1],[1,0,0,-1]],
                   "odd":[[1,0,-1,-1],[1,0,1,0]],
                   "rise":[[-1,0,1,1],[-1,1,1,0]]},
            scenarios={"flat":["offset","odd","rise"],"split":["pulse","rise","odd"]},
            slots=[0,3,7,10],budgets=[4,5,6],
            sample="All A12 scored live48 contexts plus every non-singleton first-read group on new waves, one vote per state",
            baseline="A11 standalone full reassess, A12 standalone delta as call-count control",
            orders=["full","batch","batch","full"],cap=48,
            timer="Alternate first implementation per state; reverse on paired passes. Warm sessions, time begin + advance + summarize. No cross-decision cache.",
            gate="All histories, pending, pruning and scores agree. All pending after 8 resume to 48. Faster only if batch wins all four total times.",
            groups="actions <=4 vs >4; expansions 0, 1-8, >8")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path,PLAN)
    print(sha(path))

"""A12 protocol locked before scoring."""
from si.bridge import HERE,sha,write_json

OUT = HERE/"evidence/online/a12"
PLAN = dict(
    waves={"still":[[-1,-1,-1,-1],[1,1,1,1]],
           "local":[[0,0,-1,0],[0,1,0,0]],
           "fold":[[1,-1,-1,1],[0,1,1,0]],
           "skew":[[-1,0,0,1],[1,1,-1,0]],
           "swap":[[1,-1,1,0],[-1,0,1,1]],
           "unit":[[0,0,0,0],[1,1,1,1]],
           "quiet":[[0,0,0,0],[0,0,0,0]]},
    scenarios={"still":["still","skew","swap"],"local":["local","skew","swap"],
               "fold":["fold","skew","swap"],"restricted":["still","unit","quiet"]},
    slots=[1,4,8,11],first=0,budgets=[4,5,6],read=1,switch=2,
    modes=["gain8","live8","delta8","live48","delta48","oracle"],
    objective="Exact A11 rank semantics. Compare dynamic policy with A10 static at 8 only after every update agrees.",
    metrics="unique, remaining, worst, spent, selector fuel, host partitions, rank updates and paired local elapsed times",
    recovery="8+40 vs direct 48, persisted live search and incremental state; cold session initialization separate",
    gate="No differential drift in ranking, expansion, stop or inverse set. No automatic promotion.")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError("A12 already registered")
    write_json(path,PLAN)
    print(sha(path))

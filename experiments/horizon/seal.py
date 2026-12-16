"""A8 held-out tasks. A7 uniform is a regression only."""
from si.bridge import HERE,sha,write_json

OUT = HERE/"evidence/online/a8"
PLAN = dict(
    waves={"drift":[[1,1,1,1],[-1,-1,-1,-1]],
           "line":[[0,1,1,0],[0,0,-1,0]],
           "balanced":[[0,1,0,1],[1,0,1,0]],
           "crest":[[0,-1,1,0],[1,0,1,-1]],
           "reverse":[[1,0,-1,1],[-1,1,0,0]],
           "flatA":[[-1,-1,-1,-1],[0,0,0,0]],
           "flatB":[[-1,-1,-1,-1],[1,1,1,1]]},
    scenarios={"drift":["drift","crest","reverse"],"line":["line","crest","reverse"],
               "balanced":["balanced","crest","reverse"],"restricted":["flatA","flatB","drift"]},
    slots=[2,4,7,9], first=0, budgets=[4,5,6], read=1, switch=2,
    modes=["rate","one","two","oracle"], catalog="A7 54 exact candidates; no training",
    objective="rate=A7; one=max immediate singletons; two=sum of per-outcome best singleton counts within two reads, replanning after each observation",
    ties="one and two: prefer more immediate singletons, then cheaper first action, then smaller index",
    stop="unique or no affordable split; oracle can stop early to save cost",
    oracle="maximize singleton count then minimize total cost over all adaptive trees",
    gate="complete inverse sets, no overspend, independent exact agreement; report objective vs depth deltas and costs, no automatic promotion")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    p = OUT/"seal.json"
    if p.exists():
        raise FileExistsError("A8 seal exists")
    write_json(p,PLAN)
    print(sha(p))

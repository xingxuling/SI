"""Precommit A10 inputs and evaluation before running any policy."""
from si.bridge import HERE,sha,write_json

OUT = HERE/"evidence/online/a10"
PLAN = dict(
    waves={"rise":[[0,0,0,1],[0,-1,0,0]],
           "shift":[[-1,1,0,0],[0,0,1,1]],
           "even":[[0,0,0,0],[1,1,1,1]],
           "slope":[[1,1,0,-1],[0,1,-1,1]],
           "split":[[0,-1,1,-1],[1,-1,0,0]],
           "sink":[[1,1,1,1],[-1,-1,-1,-1]],
           "zero":[[0,0,0,0],[0,0,0,0]]},
    scenarios={"rise":["rise","slope","split"],"shift":["shift","slope","split"],
               "even":["even","slope","split"],"restricted":["even","sink","zero"]},
    slots=[0,2,5,11], first=0, budgets=[4,5,6], read=1, switch=2,
    modes=["cap8","order8","gain8","cap48","order48","gain48","three","oracle"],
    catalog="54 exact known models; first probe mandatory. A9 cases excluded from scoring",
    unit="per-decision expansion of one nonsingleton outcome with >=2 cost units left",
    selection="order and gain both skip proven zero headroom; gain prioritizes size minus one-read singleton count descending; ties in stable action and outcome order",
    fallback="retain shallow value for deferred branches; score zero with unresolved gains means pending, not impossibility",
    comparison="A9 bulk limits and fixed three; uniform-target exhaustive control; same observation costs",
    metrics="unique, remaining candidate sum and worst size, paired wins/losses, spend, expansions, SI fuel and host partitions",
    gate="independent branch audit, exact inverse sets and quotas, no automatic promotion")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    p = OUT/"seal.json"
    if p.exists():
        raise FileExistsError("A10 manifest exists")
    write_json(p,PLAN)
    print(sha(p))

"""A6 public preregistration. Keep A5 historical evidence unchanged."""
from si.bridge import HERE, write_json, sha

OUT = HERE/"evidence/online/a6"
PLAN = dict(
    test=[["phase",[1,0,0,-1],[1,1,-1,0],5],
          ["pair",[0,1,0,-1],[1,0,1,0],0],
          ["single",[-1,0,0,0],[0,0,1,0],7],
          ["flat",[1,1,1,1],[0,0,0,0],1]],
    rescue=["extra",[0,1,-1,0],[1,-1,0,0]],
    catalog="A5 exact 54 operators. Same order. 3 frames by 4 nodes. No retraining.",
    modes=["late","python","si"], budgets=[1,2,3,6,12],
    objective="Minimize largest equal-reading bucket, lowest remaining position on ties",
    stopping="unique or exhausted; dynamic modes also stop if every remaining position is constant",
    control="fixed first position per wave then A5 t3-first chronological; stop only on uniqueness or exhaustion",
    extra="one new excitation only after SI unresolved stop, charge its scalar reads separately",
    gate="all truth and ties retained; exact independent replay; same SI and Python decisions and stopping",
    cost="per-wave scalar reads, selector calls and primitive fuel, cache misses; no wall-time ranking")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    p = OUT/"seal.json"
    if p.exists():
        raise FileExistsError("A6 plan already exists")
    write_json(p,PLAN)
    print(sha(p))

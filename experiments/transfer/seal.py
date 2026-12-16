"""A5 protocol frozen before training. Probe index = 4*(time-1)+node."""
from si.bridge import HERE, write_json, sha

OUT = HERE/"evidence/online/a5"
PLAN = dict(
    train=[["local", [0,0,0,0], [1,0,0,0], 0], ["dipole", [0,1,0,0], [1,-1,0,0], 1]],
    trainTargets=["free-end","zero-end"],
    test=[["mixed",[1,0,-1,0],[0,-1,1,1],2], ["sparse",[0,0,0,-1],[0,1,0,0],3],
          ["symmetric",[0,0,0,0],[1,1,1,1],2]],
    testTargets=["free-end","zero-end","periodic"],
    catalog="54 labeled operators, common to all splits; no topology holdout",
    training="per ambiguous first reading vote for frame with lowest sum of squared bucket sizes over its best scalar probe; earliest tie",
    keys=["t2","t3"], modes=["parent","child","late","minimax"], budgets=[1,2,3,6,12],
    schedule="first probe fixed; chronological vs learned frame first vs t3 first vs online minimax; stop when unique",
    grading="truth retained, entire inverse set, singleton and ambiguity, maximum exact residual on observed and unobserved slots",
    gate="exact inverses, zero measured residual, genuine changed selections, complete rollback; no automatic promotion")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    p = OUT/"seal.json"
    if p.exists():
        raise FileExistsError("Plan already frozen")
    write_json(p,PLAN)
    print(sha(p))

"""A11 fixed inputs and comparison policy."""
from si.bridge import HERE,sha,write_json

OUT = HERE/"evidence/online/a11"
PLAN = dict(
    waves={"swell":[[-1,-1,-1,-1],[0,0,0,0]],
           "edge":[[0,1,0,0],[-1,0,0,0]],
           "axis":[[1,0,0,-1],[0,-1,1,0]],
           "blue":[[1,-1,0,1],[0,1,1,-1]],
           "gold":[[0,1,-1,-1],[1,0,-1,1]],
           "up":[[0,0,0,0],[1,1,1,1]],
           "down":[[1,1,1,1],[0,0,0,0]]},
    scenarios={"swell":["swell","blue","gold"],"edge":["edge","blue","gold"],
               "axis":["axis","blue","gold"],"restricted":["swell","up","down"]},
    slots=[3,4,6,10], first=0, budgets=[4,5,6], read=1, switch=2,
    modes=["order8","gain8","live8","order48","gain48","live48","three","oracle"],
    unit="one resolved third-step child. Caps per decision. A10 even excluded from scoring.",
    rule="rank lower bounds; keep incumbent at lower and rank other upper bounds. Expand strongest challenger largest gap, stable ties. Certify only if no threat. If all lower scores zero, expand best positive upper.",
    tie="more immediate singletons then lower cost then index; stop on certified zero",
    checkpoint="resume same decision from verified snapshot; observed prefix and planner image must match. 8+40 equals 48",
    metrics="unique, remaining, worst, cost, paired losses, reassignments, deferred and pruned work, SI fuel",
    gate="independent bounds, certificates, event replay, no quota overruns, persistence round trip")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    p = OUT/"seal.json"
    if p.exists():
        raise FileExistsError("A11 manifest exists")
    write_json(p,PLAN)
    print(sha(p))

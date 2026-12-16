"""Freeze A7 availability and budgets before generating any waveforms."""
from si.bridge import HERE, sha, write_json

OUT = HERE/"evidence/online/a7"
PLAN = dict(
    waves={
        "even":[[0,0,0,0],[-1,-1,-1,-1]],
        "offset":[[1,-1,0,0],[0,0,0,1]],
        "mirror":[[1,0,0,1],[0,1,1,0]],
        "extra":[[0,1,-1,0],[1,-1,0,0]],
        "cross":[[-1,0,1,0],[0,1,-1,1]],
        "level":[[1,1,1,1],[-1,-1,-1,-1]],
        "still":[[0,0,0,0],[0,0,0,0]]},
    scenarios={"uniform":["even","extra","cross"],"pulse":["offset","extra","cross"],
               "reflection":["mirror","extra","cross"],"restricted":["even","level","still"]},
    slots=[0,5,10,11], first=0, readCost=1, switchCost=2,
    availability="all three resets available after mandatory first read; return costs same; no repeated slot per excitation",
    modes=["stay","fixed","si","oracle"], budgets=[3,4,6,10],
    objective="SI maximizes worst-case eliminations per cost. Break ties by lower cost then action index.",
    control="stay uses initial only; fixed switches once to second (A6 extra except restricted) when initial cannot split; both use scalar minimax",
    oracle="exhaustive adaptive tree maximizing singleton targets then minimizing total spend at budgets <=6",
    gate="exact inverses, no overrun, agreement with independent greedy decisions and stops; report optimality gaps",
    catalog="same 54 exact SI operators; no training; position=4*(frame-1)+node")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    p = OUT/"seal.json"
    if p.exists():
        raise FileExistsError("Do not overwrite seal")
    write_json(p,PLAN)
    print(sha(p))

"""Lock policy, unseen waves and time accounting before A21 runs."""
from si.bridge import HERE,write_json,sha

OUT = HERE/"evidence/online/a21"
PLAN = dict(waves={"idle":[[1,1,-1,0],[0,0,0,0]],
                   "high":[[0,-1,1,1],[1,1,1,1]],
                   "low":[[-1,-1,1,0],[-1,-1,-1,-1]],
                   "veer":[[1,1,0,-1],[1,0,-1,1]],
                   "saw":[[0,1,1,-1],[0,-1,1,-1]],
                   "wave":[[1,0,0,-1],[1,-1,1,-1]],
                   "peak":[[-1,-1,1,0],[0,1,-1,-1]]},
            scenarios={"idle21":["idle","veer","saw"],"up21":["high","peak","wave"],
                       "down21":["low","wave","veer"],"v21":["veer","peak","saw"],
                       "w21":["wave","saw","peak"]},
            slots=[0,3,6,9],prefixes=[[0],[0,1]],remaining=[0,1,2,4,5],
            sample="All non-singleton prefixes on new waves, 54 catalog models.",
            artifact=sha(HERE/"evidence/online/a20/decision.json"),source=sha(HERE/"experiments/lazy/backend.py"),cap=48,
            modes=["a20","a21"],policy="Same A20 decisions and compiled outputs. A21 trusted read-only artifact. No cold timing feedback.",
            coldPairs=100,sessionSize=8,cold="100 spaced starts. Alternate first arm. Parent times spawn to first reply; same process to eighth reply and exit for short session. Eight consecutive cases modulo count.",
            warm="Three independent workers. Two mirrored passes after warmup, setup per arm recorded. Both use the existing trusted A20 bundle. Charge setup and first use.",
            metrics="Total and nearest rank P50 P95 P99 per first response, whole 8-request session and warm request. Cold is nested within short. No trimming.",
            gate="Check all outputs, costs and restores. No promotion. Gate warm on all workers. Report setup and generation separately and add to totals.",
            resume="Pending after 1 and 8 to 48 across processes. Validate invalidation, fallback and absence of SI compilation on cache hits.")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path,PLAN)
    print(sha(path))

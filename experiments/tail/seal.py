"""Lock policy, unseen waves and time accounting before A23 runs."""
from si.bridge import HERE,write_json,sha

OUT = HERE/"evidence/online/a23"
PLAN = dict(waves={"idle":[[1,0,-1,1],[0,0,0,0]],
                   "high":[[-1,1,0,1],[1,1,1,1]],
                   "low":[[1,-1,1,-1],[-1,-1,-1,-1]],
                   "veer":[[0,1,0,-1],[1,0,-1,1]],
                   "saw":[[-1,1,1,-1],[0,-1,1,-1]],
                   "wave":[[1,0,1,0],[1,-1,1,-1]],
                   "peak":[[1,-1,1,-1],[0,1,-1,-1]]},
            scenarios={"idle23":["idle","veer","saw"],"up23":["high","peak","wave"],
                       "down23":["low","wave","veer"],"v23":["veer","peak","saw"],
                       "w23":["wave","saw","peak"]},
            slots=[0,1,4,11],prefixes=[[0],[0,1]],remaining=[0,1,2,4,5],
            sample="54 models. Select by A22 logical calls only, no timings. Up to 120 each of multiple, single, none at evenly spaced indices; interleave.",
            artifact=sha(HERE/"evidence/online/a20/decision.json"),source=sha(HERE/"experiments/tail/backend.py"),cap=48,
            modes=["a22","a23"],policy="Same A21 decisions and compiled outputs. A23 trusted read-only artifact. No cold timing feedback.",
            coldPairs=100,sessionSize=8,cold="100 spaced starts. Alternate first arm. Parent times spawn to first reply; same process to eighth reply and exit for short session. Eight consecutive cases modulo count.",
            warm="Five independent workers. Clear both memo tables after warmup. Two mirrored passes (first unseen then repeated), no clearing between passes, setup per arm recorded. Both use the existing trusted A20 bundle. Charge setup, first use and both bindings. Pure warm gate requires pooled and all five workers faster per metric including multi-call P99. Separate diagnostic replay for wall and thread CPU.",
            metrics="Total and nearest rank P50 P95 P99 per first response, whole 8-request session and warm request. Cold is nested within short. No trimming.",
            gate="Check all outputs, costs and restores. No promotion. Gate warm on all workers. Report setup and generation separately and add to totals.",
            resume="Pending after 1 and 8 to 48 across processes. Validate invalidation, fallback and absence of SI compilation on cache hits.")


from itertools import permutations
for i, triple in enumerate(permutations(["veer","idle","peak","high","low","wave","saw"],3)):
    if i%12==0 and list(triple) not in PLAN["scenarios"].values():
        PLAN["scenarios"][f"extra23-{i}"] = list(triple)


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path,PLAN)
    print(sha(path))

"""Lock policy, unseen waves and time accounting before A15 runs."""
from itertools import permutations
from si.bridge import HERE,write_json,sha

OUT = HERE/"evidence/online/a15"
PLAN = dict(waves={"still15":[[-1,1,1,-1],[0,0,0,0]],
                   "slope15":[[1,1,-1,0],[0,1,0,-1]],
                   "wave15":[[1,-1,-1,0],[1,0,1,-1]],
                   "pair15":[[0,1,1,-1],[1,-1,-1,1]],
                   "end15":[[1,-1,0,1],[1,0,0,1]]},
            scenarios={"quiet15":["still15","slope15","pair15"],
                       "bend15":["slope15","wave15","end15"],
                       "turn15":["wave15","end15","pair15"],
                       "mix15":["pair15","slope15","wave15"]},
            slots=[0,3,5,11],prefixes=[[0],[0,1]],remaining=[1,2,4,5],
            sample="Each non-singleton prefix once per remaining budget, all 54 models",
            policy="Vote per A14 state by observed ceiling demand 0,1,2-4,5+. Batch on ties. No test feedback.",
            training="30605470ef606a33d7d3935e68cd43e072c80041ef9b363880dddf3549bd8ec6",
            source=sha(HERE/"examples/route.si"),
            orders=[list(p) for p in permutations(["batch","shared","auto"])],cap=48,
            timer="Warm. Measure all grouping, structure, choice, execution and summary. Same reuse for shared and auto. Original full outside timing.",
            metrics="Total inclusive ns, six pass totals, pooled nearest-rank P50 P95 P99 max, setup separately",
            gate="Compare against A13 batch and reuse-matched fixed batch separately. Require all pass totals, pooled P95 and P99 strictly faster. No promotion.",
            resume="All pending after 8 resume +40 in fresh process vs 48. Additional checkpoints at 1 if pending.")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path,PLAN)
    print(sha(path))

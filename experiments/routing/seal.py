"""Lock policy, unseen waves and time accounting before A14 runs."""
from itertools import permutations
from si.bridge import HERE,write_json,sha

OUT = HERE/"evidence/online/a14"
PLAN = dict(waves={"calm":[[0,1,-1,1],[0,0,0,0]],
                   "front":[[1,-1,1,1],[1,1,0,-1]],
                   "back":[[-1,1,0,-1],[0,1,-1,-1]],
                   "peak":[[1,0,1,-1],[1,-1,0,1]],
                   "cut":[[-1,0,-1,1],[0,-1,1,1]]},
            scenarios={"slow":["calm","front","peak"],"east":["front","back","cut"],
                       "west":["back","peak","front"],"sharp":["peak","cut","back"]},
            slots=[0,2,6,9],prefixes=[[0],[0,1]],remaining=[0,1,2,3,4,5],
            sample="Each non-singleton observed prefix once per remaining budget",
            policy="A13 four-pass winner vote per state. Bin by left<=1 and pool<=3. Batch on ties.",
            training="6b98545fd5fc5a5c247bff79412418ce29de8fb4ea0ec273c865bccee33c591b",
            source=sha(HERE/"examples/route.si"),
            orders=[list(p) for p in permutations(["full","batch","auto"])],cap=48,
            timer="Warm planners, counter + route + begin + advance + summarize. Rotate order per state. No timing feedback.",
            metrics="Total ns per pass, pooled nearest-rank p50,p95,p99,max; report cold setup separately",
            gate="Faster requires every paired pass total below both. Tail improvement requires lower pooled p95 and p99 than both. No default change.",
            resume="Save all pending after 8. Compare fresh-process +40 to direct 48.")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path,PLAN)
    print(sha(path))

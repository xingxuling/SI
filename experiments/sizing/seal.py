"""Lock policy, unseen waves and time accounting before A16 runs."""
from si.bridge import HERE,write_json,sha

OUT = HERE/"evidence/online/a16"
PLAN = dict(waves={"pause":[[1,-1,0,-1],[0,0,0,0]],
                   "twin":[[1,0,-1,1],[1,1,1,1]],
                   "even":[[0,1,1,1],[-1,-1,-1,-1]],
                   "curl":[[1,-1,1,-1],[0,-1,1,-1]],
                   "bend":[[0,1,0,-1],[-1,1,1,0]],
                   "step":[[-1,1,0,1],[0,0,1,-1]],
                   "tilt":[[0,-1,-1,1],[1,-1,0,-1]]},
            scenarios={"pause16":["pause","curl","bend"],"twin16":["twin","tilt","step"],
                       "even16":["even","step","bend"],"curl16":["curl","tilt","bend"],
                       "tilt16":["tilt","step","curl"]},
            slots=[0,2,5,10],prefixes=[[0],[0,1]],remaining=[2,4,5],
            sample="All non-singleton model groups after each prefix. 54 catalog models.",
            source=sha(HERE/"examples/sizing.si"),unit=32,capacity=64,maxWeight=18,
            policy="Greedy ordered SI admission. Charge ceil(sum(1+bucket count per option)/32) per distinct request. No feedback.",
            calibration="A15 only. No held-out adaptation.",
            orders=[["fixed32","auto","fixed64"],["fixed64","auto","fixed32"],
                    ["fixed64","fixed32","auto"],["auto","fixed32","fixed64"],
                    ["auto","fixed64","fixed32"],["fixed32","fixed64","auto"]],cap=48,
            timer="Three fresh workers, two opposite passes each. Time grouping, sizing, queue, scores, selection, deeper work and summary. Setup separately.",
            metrics="Six totals and pooled nearest-rank P50 P95 P99 max; worker tails; per-phase elapsed.",
            gate="Primary fixed32. Require lower pooled P99 and lower P99 in all workers for consistent tail win. Audit total and P95 separately. Fixed64 control.",
            resume="All pending after 1 and 8 to 48 in fresh processes. Match direct and full histories.")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path,PLAN)
    print(sha(path))

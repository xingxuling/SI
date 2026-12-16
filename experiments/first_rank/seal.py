"""Lock policy, unseen waves and time accounting before A19 runs."""
from si.bridge import HERE,write_json,sha

OUT = HERE/"evidence/online/a19"
PLAN = dict(waves={"plain":[[-1,0,1,0],[0,0,0,0]],
                   "up":[[0,-1,1,0],[1,1,1,1]],
                   "down":[[1,-1,0,0],[-1,-1,-1,-1]],
                   "hook":[[1,-1,1,1],[0,-1,1,-1]],
                   "step":[[0,1,-1,-1],[1,0,1,-1]],
                   "half":[[-1,1,0,1],[1,1,0,-1]],
                   "crest":[[1,1,-1,-1],[1,0,-1,1]]},
            scenarios={"flat19":["plain","hook","step"],"up19":["up","crest","half"],
                       "down19":["down","step","hook"],"hook19":["hook","crest","half"],
                       "step19":["step","half","hook"]},
            slots=[0,2,7,11],prefixes=[[0],[0,1]],remaining=[0,1,2,4,5],
            sample="All non-singleton prefixes, 54 catalog models, including zero remaining budget.",
            source=sha(HERE/"examples/rankcache.si"),cap=48,
            modes=["a18","a19"],policy="Eager A18 compiled rules for both. A19 uses them also at first rank. Seed the same decision cache.",
            coldPairs=100,cold="Evenly spaced states in input order. Alternate first arm. Each invocation a fresh interpreter; time spawn through exit including generation and one decision.",
            warm="Three independent workers. Two mirrored passes per state after initialization and untimed parity warmup. Also report setup-inclusive totals.",
            metrics="Total and nearest-rank P50 P95 P99 max for cold and warm separately. No outlier removal.",
            gate="Warm improvement requires pooled and all three workers; cold descriptive, also split by execution order. No promotion.",
            resume="Pending after 1 and 8 to 48 in fresh processes; compare full A19 states and A18 logical budgets.")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path,PLAN)
    print(sha(path))

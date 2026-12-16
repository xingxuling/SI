"""Lock policy, unseen waves and time accounting before A18 runs."""
from si.bridge import HERE,write_json,sha

OUT = HERE/"evidence/online/a18"
PLAN = dict(waves={"still":[[1,0,1,0],[0,0,0,0]],
                   "high":[[1,0,0,-1],[1,1,1,1]],
                   "low":[[0,1,1,0],[-1,-1,-1,-1]],
                   "spin":[[1,1,-1,-1],[-1,1,0,1]],
                   "sine":[[1,0,-1,0],[1,-1,1,0]],
                   "cross":[[1,-1,0,1],[0,1,-1,1]],
                   "top":[[-1,1,0,1],[1,0,1,-1]]},
            scenarios={"still18":["still","spin","sine"],"high18":["high","top","cross"],
                       "low18":["low","sine","spin"],"spin18":["spin","top","cross"],
                       "sine18":["sine","cross","top"]},
            slots=[0,3,6,10],prefixes=[[0],[0,1]],remaining=[2,4,5],
            sample="Every non-singleton prefix, 54 models. Report all and expanded cohorts separately.",
            source=sha(HERE/"examples/rankcache.si"),
            policy="Same A17 first decision and deep scores. Compare A17, bounded SI rank tree without cache, and with cache. Only reranking changes.",
            orders=[["a17","cached","fresh"],["fresh","cached","a17"],
                    ["fresh","a17","cached"],["cached","a17","fresh"],
                    ["cached","fresh","a17"],["a17","fresh","cached"]],cap=48,
            timer="Three fresh workers, mirrored pairs. Include cache, invalidation, copy and release. Cold setup separate.",
            metrics="Nearest-rank P95 and P99 and totals per worker and pooled.",
            gate="Stable per metric requires pooled and all three workers faster than A17. Report cache ablation separately.",
            resume="All pending after 1 and 8 to 48 in fresh processes. Logical budgets unchanged, physical costs separate.")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path,PLAN)
    print(sha(path))

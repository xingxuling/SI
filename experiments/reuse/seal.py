"""Lock policy, unseen waves and time accounting before A17 runs."""
from si.bridge import HERE,write_json,sha

OUT = HERE/"evidence/online/a17"
PLAN = dict(waves={"rest":[[1,1,0,-1],[0,0,0,0]],
                   "level":[[0,1,0,-1],[1,1,1,1]],
                   "line":[[-1,-1,1,0],[-1,-1,-1,-1]],
                   "zig":[[1,0,-1,1],[-1,1,0,1]],
                   "dip":[[-1,1,-1,1],[1,-1,1,0]],
                   "dash":[[1,-1,0,-1],[0,1,-1,1]],
                   "crest":[[-1,1,1,0],[1,0,1,-1]]},
            scenarios={"rest17":["rest","zig","dip"],"level17":["level","crest","dash"],
                       "line17":["line","dip","zig"],"zig17":["zig","crest","dash"],
                       "dip17":["dip","dash","crest"]},
            slots=[0,1,6,11],prefixes=[[0],[0,1]],remaining=[2,4,5],
            sample="Every non-singleton prefix, 54 catalog models, no target labels.",
            source=sha(HERE/"examples/reuse.si"),
            policy="A16 auto sizing. A16 unchanged vs copy-on-write alone vs copy-on-write and SI score reuse. Same quotas, no cross-decision cache.",
            orders=[["a16","reuse","copy"],["copy","reuse","a16"],
                    ["copy","a16","reuse"],["reuse","a16","copy"],
                    ["reuse","copy","a16"],["a16","copy","reuse"]],cap=48,
            timer="Three fresh workers, two mirrored passes each. Include cache, copy, grouping, SI and postprocessing. Separate startup.",
            metrics="Six totals, pooled nearest-rank P50 P95 P99 max, per-worker totals and tails.",
            gate="Against A16 require lower pooled AND all three worker values for total, P95, P99 separately. Copy-only ablation. No promotion.",
            resume="All pending after 1 and 8 to 48 in fresh processes. Exact state within mode, equal histories and logical budgets across modes.")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError(path)
    write_json(path,PLAN)
    print(sha(path))

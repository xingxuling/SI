"""A9: register held-out initial states, scoring, stopping and compute allowances."""
from si.bridge import HERE,sha,write_json

OUT = HERE/"evidence/online/a9"
PLAN = dict(
    waves={"bias":[[0,-1,0,-1],[1,0,1,0]],
           "tip":[[0,0,1,0],[-1,0,0,0]],
           "equal":[[1,1,1,1],[1,1,1,1]],
           "forward":[[0,-1,1,1],[1,0,-1,0]],
           "back":[[1,0,0,-1],[-1,1,1,0]],
           "low":[[-1,-1,-1,-1],[-1,-1,-1,-1]],
           "quiet":[[0,0,0,0],[0,0,0,0]]},
    scenarios={"bias":["bias","forward","back"],"tip":["tip","forward","back"],
               "equal":["equal","forward","back"],"restricted":["equal","low","quiet"]},
    slots=[1,3,6,8], first=0, budgets=[4,5,6], read=1, switch=2,
    modes=["two","stop","cap8","cap48","three","oracle"],
    caps={"cap8":8,"cap48":48},
    unit="one unresolved child subtree with at least two units left; per decision, not an RL fuel limit",
    rule="two uses A8; stop allows abstention if best predicted singleton count is zero; cap modes deepen only if two-step value below pool size and 0 < eligible subtrees <= cap; three always evaluates depth three; all except two allow stopping",
    scores="maximize singleton count within horizon; tie by immediate singletons then lower fee then index; replan every step",
    metrics="unique first, sum of remaining candidate counts second, cost third; no advantage claimed for saving cost by dropping coverage",
    oracle="A8 comparator maximizes singletons then minimizes spend; report remaining sets independently",
    gate="all inverse sets exact; no overspend or cap overrun; independent tree verification; no promotion")


if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError("A9 already registered")
    write_json(path,PLAN)
    print(sha(path))

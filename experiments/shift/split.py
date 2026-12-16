"""Commit the split and scoring protocol before running any policy."""
from itertools import combinations, permutations
from hashlib import sha256
from si.bridge import HERE, write_json, sha

OUT = HERE / "evidence/online/a3"
N = range(5)
E = tuple(combinations(N, 2))
D = tuple((i, i) for i in N)
PROBES = D + E


def orbit(edges):
    return {"".join("1" if tuple(sorted((perm[a], perm[b]))) in edges else "0"
                    for a, b in E) for perm in permutations(N)}


def manifest():
    families = {}
    for n in range(4, 11):
        for edges in combinations(E, n):
            reached = {0}
            for _ in range(4):
                for a, b in edges:
                    if a in reached or b in reached:
                        reached.update([a, b])
            if len(reached) == 5:
                key = min(orbit(set(edges)))
                families[key] = sorted(sum(i in edge for edge in edges) for i in N)
    known = sorted(k for k, d in families.items() if d in ([1,1,2,2,2], [2]*5))
    other = sorted(set(families)-set(known), key=lambda k: sha256(("A3:"+k).encode()).digest())
    return dict(known=known, development=other[:5], validation=other[5:9], test=other[9:],
                parameters="known shapes only, twiceCourantSquared=2",
                corruption="known shapes only, one of 15 readings incremented mod 4",
                policies=["singleton", "edges", "degree", "strict"], budgets=[6,10,12,15],
                metrics=["correct", "false_accept", "unknown", "budget_exhausted", "measurements"],
                contract="fixed policies; enumerate all labelings after split; report each family separately")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT/"split.json"
    if path.exists():
        raise FileExistsError("Refusing to replace frozen split")
    write_json(path, manifest())
    print(sha(path))

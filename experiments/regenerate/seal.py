"""A4 preregistration. No scoring or policy inputs here."""
from hashlib import sha256
from itertools import permutations, combinations
from si.bridge import HERE, write_json, sha

OUT = HERE/"evidence/online/a4"
E = tuple(combinations(range(6),2))
P = tuple((i,i) for i in range(6)) + E


def manifest():
    path = [(i,i+1) for i in range(5)]
    families = {}
    for name, edges in [("path",path),("cycle",path+[(0,5)]),
                        ("fork",[(0,1),(0,2),(0,3),(3,4),(4,5)])]:
        variants = set()
        for perm in permutations(range(6)):
            graph = {tuple(sorted((perm[a],perm[b]))) for a,b in edges}
            variants.add("".join(str(int(e in graph)) for e in E))
        families[name] = sorted(variants, key=lambda b:sha256(("A4:"+b).encode()).digest())[:60]
    return dict(families=families, training="A3 degree budget 15 false accepts only",
                rule="most frequent unordered endpoint class at parent stop; check all matching skipped edges",
                ties=["empty-empty","empty-full","empty-open","full-full","full-open","open-open"],
                modes=["parent","child","strict","equal_cost"], budgets=[16,21],
                control="first skipped positions, matching child count at clean candidate prefix",
                corruption="path and cycle, each position +1 mod 4 once",
                gate="preserve clean and fork; fewer false accepts than parent at 21; report cost and matched control")


if __name__ == "__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    path = OUT/"seal.json"
    if path.exists():
        raise FileExistsError("A4 seal already exists")
    write_json(path,manifest())
    print(sha(path))

"""Independent finite catalog replay of the archived native policy and fixed probe budgets."""
from collections import Counter
from itertools import combinations, combinations_with_replacement
from math import comb

from fusion import OUT, verify, check
from si.bridge import read_json, write_json
from wave_inversion import independent_graphs, reference_matrix, inventory


def run():
    report = read_json(OUT/"report.json")
    restored = verify(report)
    check(restored["imageRoot"] == report["recoveredImage"], "Reverse compilation changed")
    labels = list("abcd")
    probes = {f"pulse-{labels[j]}-read-{labels[i]}":(i,j)
              for i,j in combinations_with_replacement(range(4),2)}
    rows = {}
    for edges, ring in independent_graphs(labels):
        for boundary in (["periodic"] if ring else ["zero-end","free-end"]):
            for factor in (1,2):
                key = (edges,boundary,factor)
                matrix = reference_matrix(labels,key)
                rows[key] = {name:f"r{2*matrix[i][j]}" for name,(i,j) in probes.items()}
    fixed = []
    for size in range(1,len(probes)+1):
        scores = []
        for subset in combinations(probes,size):
            groups = {tuple(row[name] for name in subset) for row in rows.values()}
            scores.append((len(groups),subset))
        best, witness = max(scores)
        fixed.append({"budget":size,"tested":comb(len(probes),size),"bestGroups":best,"probes":list(witness)})
        if best == len(rows):
            break
    for entry in report["generations"]:
        data = read_json(OUT/f"g{entry['generation']:02}.json")
        table = {tuple(path):data["native"]["state"][f"probe.p{i}"] for i,path in enumerate(data["inputs"])}
        paths = {}
        for key, answers in rows.items():
            path = ()
            used = set()
            while table[path] != "stop":
                probe = table[path]
                check(probe not in used,"Repeated probe")
                used.add(probe)
                path += (answers[probe],)
            paths[key] = path
        sizes = Counter(paths.values())
        check(len(sizes) == entry["leaves"] and sum(map(len,paths.values())) == entry["queries"]
              and sum(comb(n,2) for n in sizes.values()) == entry["unresolvedPairs"],"Metrics differ")
    decoded = {tuple(item["answers"]):item["model"] for item in read_json(OUT/"identifications.json")}
    check(all(decoded[path] == inventory(key) for key,path in paths.items()), "Wrong model identification")
    comparison = {"fixed":fixed,"adaptive":entry,"models":len(rows),
                  "generations":len(report["generations"]),"status":"PASS_FINITE_CATALOG"}
    write_json(OUT/"comparison.json",comparison)
    print(len(rows),len(fixed),entry["generation"],entry["queries"],entry["depth"])


if __name__ == "__main__":
    run()

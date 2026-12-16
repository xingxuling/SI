"""Local row certificates for a known catalog plus free-end unit-edge graphs."""
from itertools import combinations
from ai_review import PROBES, LABELS

P = tuple(PROBES)


def alternatives(expected, seen):
    rows = []
    for i in range(len(LABELS)):
        edges = [p for p, (a, b) in PROBES.items() if a != b and i in (a, b)]
        diagonal = next(p for p, pair in PROBES.items() if pair == (i, i))
        feasible = False
        for degree in range(1, 4):
            for incident in combinations(edges, degree):
                local = {p: "r1" if p in incident else "r0" for p in edges}
                local[diagonal] = f"r{4-degree}"
                if any(seen[p] != v for p, v in local.items() if p in seen):
                    continue
                feasible = True
                diff = tuple(p for p in local if local[p] != expected[p])
                if diff:
                    rows.append(diff)
        if not feasible:
            # Even one impossible row excludes the entire extra family.
            return ()
    return tuple(rows)


def decide(table, catalog, choose, recognize):
    seen, path = {}, ()
    while table[path] != "stop":
        p = table[path]
        if p in seen:
            return "error", "repeated"
        seen[p] = yield p
        path += (seen[p],)
    if path not in catalog:
        return "unknown", None
    label, expected = catalog[path]
    while True:
        choices = tuple(p for p in P if p not in seen)
        action = choose(choices, alternatives(expected, seen))
        if action == "accept":
            return "identified", label
        if action == "ambiguous":
            return "ambiguous", None
        if action[0] != "ask" or action[1] not in choices:
            return "error", "bad_choice"
        p = action[1]
        seen[p] = yield p
        if seen[p] != expected[p]:
            # Preserve A1's full-signature recognition contract on a conflict.
            for q in P:
                if q not in seen:
                    seen[q] = yield q
            result = recognize("s" + "".join(seen[q][1:] for q in P))
            return ("unknown", None) if result == "unknown" else ("identified", result)

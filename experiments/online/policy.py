"""No test sample, scorer, or sensor enters this coroutine."""


def decide(mode, probes, table, catalog, guard, review, recognize):
    path = ()
    seen = {}
    while table[path] != "stop":
        p = table[path]
        if p in seen:
            return "error", "cyclic_policy"
        seen[p] = yield p
        path += (seen[p],)
    candidates = catalog.get(path, ())
    if not candidates:
        return "unknown", None
    if len(candidates) > 1:
        for p in probes:
            if p not in seen and len({signature[p] for _, signature in candidates}) > 1:
                seen[p] = yield p
                candidates = [(name, sig) for name, sig in candidates if sig[p] == seen[p]]
        if not candidates:
            return "unknown", None
        if len(candidates) > 1:
            return "ambiguous", sorted(name for name, _ in candidates)
    name, expected = candidates[0]
    checks = {"baseline": (), "single": (guard,), "strict": probes}[mode]
    for p in checks:
        if p not in seen:
            seen[p] = yield p
        if review(expected[p], seen[p]) != "accept":
            for q in probes:
                if q not in seen:
                    seen[q] = yield q
            label = recognize("s" + "".join(seen[q][1:] for q in probes))
            return ("unknown", None) if label == "unknown" else ("identified", label)
    return "identified", name

"""Offline differential using rational matrices and the finite IR, without the online driver."""
from collections import Counter
from itertools import combinations, product
from pathlib import Path

from ai_review import BASE, OUT as REVIEW, LABELS, PROBES, check, graph_response, signature
from wave_inversion import reference_matrix
from si.bridge import HERE, read_json, sha

OUT = HERE / "evidence/online/a1"
MODES = ("baseline", "single", "strict")


def response(model):
    return signature(reference_matrix(LABELS, (model["edges"], model["boundary"],
                                               model["twiceCourantSquared"])))


def reference(sample, mode, rules, known, old):
    path, order = (), []
    readings = dict(zip(PROBES, sample, strict=True))
    while path in rules:
        p = rules[path]
        check(p not in order, "Repeated G50 probe")
        order.append(p)
        path += ("r" + readings[p],)
    if path not in known:
        return order, "unknown", None
    index, predicted = known[path]
    extra = {"baseline": [], "single": [old["probe"]], "strict": list(PROBES)}[mode]
    for p in extra:
        if p not in order:
            order.append(p)
        if predicted[list(PROBES).index(p)] != readings[p]:
            order.extend(q for q in PROBES if q not in order)
            if sample in old["augmented"]:
                return order, "identified", "star"
            return order, "unknown", None
    return order, "identified", index


def audit():
    old = read_json(REVIEW/"report.json")
    ir = read_json(BASE/"g50.json")["ir"]
    rules = {tuple(k): v for k, v in ir["rules"]}
    rows = read_json(BASE/"identifications.json")
    known = {tuple(r["answers"]): (i, response(r["model"])) for i, r in enumerate(rows)}
    samples = read_json(OUT/"samples.json")
    expected = {s for _, s in known.values()}
    for n in range(3, 7):
        for edges in combinations(combinations(LABELS, 2), n):
            if all(any(v in e for e in edges) for v in LABELS):
                expected.add(graph_response(edges))
    check(len(samples) == len(expected) == 77 and {response(m) for _, m in samples} == expected,
          "Incomplete or duplicated cohort")
    traces = read_json(OUT/"traces.json")
    summaries = {str(b): {mode: {} for mode in MODES} for b in range(11)}
    for key, (i, mode, budget, actual) in zip(product(range(77), MODES, range(11)), traces, strict=True):
        check(key == (i, mode, budget), "Missing or reordered trial")
        group, model = samples[i]
        s = response(model)
        truth = "known" if s in {v for _, v in known.values()} else (
            "seed" if s == old["seed"] else "renamed" if s in old["augmented"] else "outside")
        check(group == truth, "Incorrect split")
        order, status, value = reference(s, mode, rules, known, old)
        events = [[p, "r"+s[list(PROBES).index(p)], "measured", budget-j-1]
                  for j, p in enumerate(order[:budget])]
        if len(order) > budget:
            events.append([order[budget], None, "blocked", 0])
            status, value = "budget_exhausted", None
        cost = min(len(order), budget)
        check(actual == dict(status=status, value=value, cost=cost, events=events),
              f"First divergence at {key}: {actual} vs {events}, {status}, {value}")
        outcome = status
        if status == "identified":
            outcome = "correct" if (s in old["augmented"] if value == "star"
                                    else response(rows[value]["model"]) == s) else "wrong"
        counts = summaries[str(budget)][mode].setdefault(group, Counter())
        counts[outcome] += 1
        counts["measurements"] += cost
    for mode, groups in summaries["10"].items():
        for group, counts in groups.items():
            row = old["strict" if mode == "strict" else "results"][group]
            baseline = mode == "baseline"
            check(counts["measurements"] == row["initialProbes" if baseline else "finalProbes"]
                  and counts["wrong"] == row.get("baselineWrong" if baseline else "wrong", 0)
                  and counts["correct"] == (54 if group == "known" else 0 if baseline else row.get("star", 0)),
                  f"Historical regression {mode}/{group}")
    for modes in summaries.values():
        for groups in modes.values():
            for group, counts in groups.items():
                groups[group] = dict(counts)
    files = [OUT/"samples.json", OUT/"traces.json", BASE/"g50.json", BASE/"g50.rbc",
             BASE/"identifications.json", REVIEW/"report.json", *[REVIEW/k for k in old["hashes"]],
             *sorted(Path(__file__).parent.glob("*.py")), HERE/"wave_inversion.py", HERE/"ai_review.py"]
    return dict(status="PASS_BOUNDED", trials=len(traces), budgets=summaries,
                hashes={p.relative_to(HERE).as_posix(): sha(p) for p in files})


if __name__ == "__main__":
    check(audit() == read_json(OUT/"report.json"), "Report or input changed")
    print("PASS_BOUNDED offline replay")

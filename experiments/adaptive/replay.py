"""Independent replay from the G50 IR, rational signatures and binary row projections."""
from collections import Counter
from itertools import product
from random import Random

from experiments.online.replay import response, OUT as A1, check, BASE, REVIEW
from si.bridge import HERE, read_json, sha
from si.core import Session
from rl.e4_source import linked
from .runner import OUT, SOURCE, P


def projections():
    for node in "abcd":
        cols = [p for p in P if node in p.split("-")]
        diagonal = f"pulse-{node}-read-{node}"
        cols.remove(diagonal)
        yield [dict(zip(cols + [diagonal], bits + (4-sum(bits),)))
               for bits in product((0, 1), repeat=3) if any(bits)]


LOCAL = list(projections())


def oracle(s, mode, rules, known, stars):
    data = dict(zip(P, map(int, s), strict=True))
    order, path = [], ()
    rng = Random(20261216)
    while path in rules:
        p = rules[path]
        check(p not in order, "Repeated G50 measurement")
        order.append(p)
        path += (f"r{data[p]}",)
    if path not in known:
        return order, "unknown", None
    index, signature = known[path]
    expected = dict(zip(P, map(int, signature)))
    while True:
        counts = Counter()
        for variants in LOCAL:
            consistent = [v for v in variants if all(v.get(p, data[p]) == data[p] for p in order)]
            if not consistent:
                return order, "identified", index
            for v in consistent:
                counts.update(p for p in v if v[p] != expected[p])
        if not counts:
            return order, "identified", index
        remaining = [p for p in P if p not in order]
        if mode == "random":
            p = rng.choice(remaining)
        elif mode == "fixed":
            p = remaining[0]
        else:
            p = max(remaining, key=counts.__getitem__)
        order.append(p)
        if data[p] != expected[p]:
            order += [q for q in P if q not in order]
            return (order, "identified", "star") if s in stars else (order, "unknown", None)


def compare(actual, prediction, s, budget, key):
    order, status, value = prediction
    events = [[p, "r"+s[P.index(p)], "measured", budget-j-1] for j, p in enumerate(order[:budget])]
    if budget < len(order):
        events.append([order[budget], None, "blocked", 0])
        status, value = "budget_exhausted", None
    check(actual == dict(events=events, cost=min(budget, len(order)), status=status, value=value),
          f"Mismatch {key}: {actual} vs {events}, {status}, {value}")


def audit():
    from experiments.online.replay import audit as audit_parent
    check(audit_parent() == read_json(A1/"report.json"), "A1 baseline changed")
    session = Session()
    image = session.adopt(read_json(OUT/"image.json"))
    check(session.build(SOURCE.read_text(encoding="utf-8")) == image, "Selector image mismatch")
    calls = read_json(OUT/"decisions.json")
    for probes, masks, action, fuel in calls:
        result = session.run([linked(probes), linked([linked(row) for row in masks])])
        check((result["value"], result["primitiveFuel"]) == (action, fuel), "SI execution drift")
        counts = Counter(p for row in masks for p in row)
        expected = ["ask", max(probes, key=counts.__getitem__)] if masks else "accept"
        check(action == expected, "SI ranking mismatch")
    rows = read_json(BASE/"identifications.json")
    known = {tuple(r["answers"]): (i, response(r["model"])) for i, r in enumerate(rows)}
    signatures = [response(r["model"]) for r in rows]
    stars = read_json(REVIEW/"report.json")["augmented"]
    rules = {tuple(k): v for k, v in read_json(BASE/"g50.json")["ir"]["rules"]}
    samples = read_json(A1/"samples.json")
    modes = ("adaptive", "fixed", "random", "python")
    traces = read_json(OUT/"traces.json")
    summaries = {str(b): {mode: {} for mode in modes} for b in range(11)}
    for key, (mode, i, budget, actual) in zip(product(modes, range(77), range(11)), traces, strict=True):
        check(key == (mode, i, budget), "Trial order changed")
        group, model = samples[i]
        s = response(model)
        compare(actual, oracle(s, mode, rules, known, stars), s, budget, key)
        outcome = actual["status"]
        if outcome == "identified":
            v = actual["value"]
            outcome = "correct" if (s in stars if v == "star" else signatures[v] == s) else "wrong"
        counts = summaries[str(budget)][mode].setdefault(group, {})
        for k, n in [(outcome, 1), ("measurements", actual["cost"])]:
            counts[k] = counts.get(k, 0) + n
    result = summaries["10"]["adaptive"]
    check(result["known"]["correct"] == 54 and result["known"]["measurements"] < 540
          and result["outside"]["unknown"] == 19, "A2 gate failed")
    shifts = read_json(OUT/"shifts.json")
    errors, example = Counter(), None
    for key, (i, p, trial) in zip(product(range(54), P), shifts, strict=True):
        check(key == (i, p), "Shift order changed")
        digits = list(signatures[i])
        digits[P.index(p)] = str((int(digits[P.index(p)])+1) % 4)
        s = "".join(digits)
        compare(trial, oracle(s, "adaptive", rules, known, stars), s, 10, key)
        if s in signatures or s in stars:
            errors["catalogOverlap"] += 1
        elif trial["status"] == "identified":
            errors["falseAccept"] += 1
            if example is None:
                example = [i, p, s, trial]
        else:
            errors["unknown"] += 1
    files = [SOURCE, HERE/"examples/relations.si", A1/"report.json", A1/"samples.json", BASE/"g50.json",
             BASE/"g50.rbc", BASE/"identifications.json", REVIEW/"recognize.json", REVIEW/"report.json",
             *[OUT/f"{name}.json" for name in ("image", "decisions", "traces", "shifts")],
             *sorted((HERE/"experiments/adaptive").glob("*.py")),
             *sorted((HERE/"experiments/online").glob("*.py"))]
    return dict(status="PASS_BOUNDED", trials=len(traces), budgets=summaries, randomSeed=20261216,
                shifts=dict(errors), firstFalseAccept=example, uniqueCalls=len(calls),
                compileFuel=image["compileFuel"], cachedSelectorFuel=sum(row[3] for row in calls),
                hashes={p.relative_to(HERE).as_posix(): sha(p) for p in files})


if __name__ == "__main__":
    check(audit() == read_json(OUT/"report.json"), "A2 evidence changed")
    print("PASS_BOUNDED A2")

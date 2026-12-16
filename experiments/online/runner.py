"""Run G50 under real observation caps. No training or kernel edits."""
from collections import defaultdict
from functools import cache
from itertools import combinations
import json
import subprocess

from ai_review import BASE, OUT as REVIEW, PROBES, LABELS, VM, check, verify
from si.bridge import HERE, read_json, write_json, sha
from si.core import Session
from .policy import decide
from .provider import drive

OUT = HERE / "evidence/online/a1"
MODES = ("baseline", "single", "strict")


def measure(model, probe):
    i, j = PROBES[probe]
    a, b = LABELS[i], LABELS[j]
    edges = model["edges"]
    k = model["twiceCourantSquared"]
    if i == j:
        degree = sum(a in edge for edge in edges) if model["boundary"] == "free-end" else 2
        value = 4 - k * degree
    else:
        value = k * int(any(a in edge and b in edge for edge in edges))
    return f"r{value}"


def worlds(rows):
    models = [r["model"] for r in rows]
    for m in models:
        yield "known", m
    for size in range(3, 7):
        for edges in combinations(combinations(LABELS, 2), size):
            # On four vertices, no isolated vertex and >=3 edges implies connectivity.
            if len(set().union(*edges)) != 4:
                continue
            if any(m["twiceCourantSquared"] == 1 and
                   set(map(tuple, m["edges"])) == set(edges) and
                   m["boundary"] in ("periodic", "free-end") for m in models):
                continue
            model = dict(edges=list(map(list, edges)), boundary="free-end", twiceCourantSquared=1)
            group = "outside"
            if size == 3:
                group = "seed" if all("a" in e for e in edges) else "renamed"
            yield group, model


def native(path, expected):
    state = json.loads(subprocess.check_output([VM, path], timeout=30))["state"]
    check(state == expected, "RCL replay changed")
    return state


def run():
    from .replay import audit
    verify(read_json(BASE/"report.json"))
    old = read_json(REVIEW/"report.json")
    for name, digest in old["hashes"].items():
        check(sha(REVIEW/name) == digest, "Changed review artifact")
    parent = read_json(BASE/"g50.json")
    state = native(BASE/"g50.rbc", parent["native"]["state"])
    guards = native(REVIEW/"review.rbc", old["native"])
    table = {tuple(path): state[f"probe.p{i}"] for i, path in enumerate(parent["inputs"])}
    rows = read_json(BASE/"identifications.json")
    catalog = defaultdict(list)
    for i, row in enumerate(rows):
        catalog[tuple(row["answers"])].append((i, {p: measure(row["model"], p) for p in PROBES}))
    session = Session()
    images = {k: session.adopt(read_json(REVIEW/f"{k}.json")) for k in ("review", "recognize")}

    @cache
    def execute(entry, *args):
        return session.backend.run(images[entry]["artifact"], entry, list(args))["value"]

    def review(x, y):
        result = execute("review", x, y)
        expected = guards[f"check.p{x[1]}{y[1]}"]
        check(result == ("accept" if expected == "accept" else ["inspect", expected]), "Guard mismatch")
        return result

    samples = list(worlds(rows))
    traces = []
    for index, (_, model) in enumerate(samples):
        for mode in MODES:
            for budget in range(11):
                policy = decide(mode, tuple(PROBES), table, catalog, old["probe"], review,
                                lambda s: execute("recognize", s))
                result = drive(policy, lambda p: measure(model, p), PROBES, budget)
                traces.append([index, mode, budget, result])
    OUT.mkdir(parents=True, exist_ok=True)
    write_json(OUT/"samples.json", samples)
    write_json(OUT/"traces.json", traces)
    report = audit()
    write_json(OUT/"report.json", report)
    print(report["status"], len(traces), report["budgets"]["10"])


if __name__ == "__main__":
    run()

"""A2: run pinned G50, then use SI to choose additional measurements."""
from functools import cache
from random import Random

from experiments.online.runner import BASE, REVIEW, native, measure, worlds, drive, verify
from si.bridge import HERE, read_json, write_json
from si.core import Session
from rl.e4_source import linked
from .policy import P, decide

OUT = HERE / "evidence/online/a2"
SOURCE = HERE / "examples/adaptive.si"


def run():
    from .replay import audit
    verify(read_json(BASE/"report.json"))
    parent = read_json(BASE/"g50.json")
    state = native(BASE/"g50.rbc", parent["native"]["state"])
    table = {tuple(path): state[f"probe.p{i}"] for i, path in enumerate(parent["inputs"])}
    rows = read_json(BASE/"identifications.json")
    catalog = {tuple(row["answers"]): (i, {p: measure(row["model"], p) for p in P})
               for i, row in enumerate(rows)}
    session = Session()
    memory = session.adopt(read_json(REVIEW/"recognize.json"))
    image = session.adopt(session.build(SOURCE.read_text(encoding="utf-8")))
    calls = []

    @cache
    def recognize(signature):
        return session.backend.run(memory["artifact"], "recognize", [signature])["value"]

    @cache
    def select(ps, masks):
        receipt = session.run([linked(ps), linked([linked(row) for row in masks])])
        calls.append([list(ps), list(map(list, masks)), receipt["value"], receipt["primitiveFuel"]])
        return receipt["value"]

    traces = []
    samples = list(worlds(rows))
    for mode in ("adaptive", "fixed", "random", "python"):
        for i, (_, model) in enumerate(samples):
            for budget in range(11):
                rng = Random(20261216)
                def choose(ps, masks):
                    if mode == "adaptive":
                        return select(ps, masks)
                    if not masks:
                        return "accept"
                    if mode == "fixed":
                        return ["ask", ps[0]]
                    if mode == "random":
                        return ["ask", rng.choice(ps)]
                    return ["ask", max(ps, key=lambda p: sum(p in m for m in masks))]

                policy = decide(table, catalog, choose, recognize)
                trial = drive(policy, lambda p: measure(model, p), P, budget)
                traces.append([mode, i, budget, trial])
    OUT.mkdir(exist_ok=True, parents=True)
    shifts = []
    for i, row in enumerate(rows):
        for changed in P:
            def perturb(p):
                reading = measure(row["model"], p)
                return f"r{(int(reading[1])+1)%4}" if p == changed else reading
            policy = decide(table, catalog, select, recognize)
            shifts.append([i, changed, drive(policy, perturb, P, 10)])
    write_json(OUT/"shifts.json", shifts)
    write_json(OUT/"image.json", image)
    write_json(OUT/"decisions.json", calls)
    write_json(OUT/"traces.json", traces)
    report = audit()
    write_json(OUT/"report.json", report)
    print(report["status"], len(traces), len(calls), report["budgets"]["10"])


if __name__ == "__main__":
    run()

"""A3. Freeze families before expanding labelings. Policy sees only probe replies."""
from functools import cache
import json
import subprocess

from ai_review import COMPILER, BOOT, VM, check
from experiments.online.provider import drive
from si.bridge import HERE, read_json, write_json, sha
from si.core import Session
from rl.e4_source import linked
from .split import N, E, PROBES, OUT, orbit

PIN = "7e7bc7df2296fbfe0f6622ae3fe5f7c89f9b4d9c864898c2b2adf30cee8d99bf"
SOURCE = HERE/"examples/degree-review.si"


def edges(bits):
    return {e for e, value in zip(E, bits, strict=True) if value == "1"}


def read(graph, k, changed, p):
    a, b = PROBES[p]
    v = 4-k*sum(a in e for e in graph) if a == b else k*int((a,b) in graph)
    return "r"+str((v+1)%4 if p == changed else v)


def cases(split):
    for group in ("known", "development", "validation", "test"):
        for family in split[group]:
            for bits in sorted(orbit(edges(family))):
                yield group, family, bits, 1, None
                if group == "known":
                    yield "parameters", family, bits, 2, None
                    for p in range(15):
                        yield "corruption", family, bits, 1, p


def native(session):
    # Project the 14 feasible row states to RCL; check every state against RL.
    rows = [(r, s) for s in range(1,5) for r in range(s+1)]
    lines = ["reality DegreeReview {",
             '  reckon freedom(r : Text, s : Text) -> Text = choose((r == "n0"), "fixed", choose((r == s), "fixed", "open"))']
    for r, s in rows:
        lines.append(f'  facet row.p{r}{s} : Text = freedom("n{r}", "n{s}")')
    src, code = OUT/"degree.rcl", OUT/"degree.rbc"
    src.write_text("\n".join(lines+["}", ""]), encoding="utf-8", newline="\n")
    subprocess.run([COMPILER, BOOT, src, code], check=True, timeout=60, capture_output=True)
    state = json.loads(subprocess.check_output([VM, code], timeout=30))["state"]
    for r, s in rows:
        check(session.run([f"n{r}", f"n{s}"], "freedom")["value"] == state[f"row.p{r}{s}"],
              "Native degree mismatch")
    write_json(OUT/"native.json", state)
    return state


def decide(mode, catalog, select):
    candidates = catalog
    seen = {}
    while candidates:
        if len(candidates) == 1 and mode == "singleton":
            break
        if mode == "edges":
            if len(seen) == 10:
                break
            p = 5 + len(seen)
        elif mode == "degree" and len(seen) >= 5:
            rows = []
            for i in N:
                incident = [j for j in seen if j >= 5 and i in PROBES[j]]
                residual = 4-int(seen[i][1])-sum(seen[j] == "r1" for j in incident)
                rows.append((residual, 4-len(incident)))
            p = select(tuple((j, *rows[a], *rows[b]) for j,(a,b) in enumerate(E,5) if j not in seen))
            if p == "accept":
                break
        else:
            if len(seen) == 15:
                break
            p = len(seen)
        seen[p] = yield p
        candidates = {key: sig for key, sig in candidates.items() if sig[p] == seen[p]}
    if not candidates:
        return "unknown", None
    if len(candidates) > 1:
        return "ambiguous", sorted(candidates)
    return "identified", next(iter(candidates))


def run():
    from .replay import audit
    check(sha(OUT/"split.json") == PIN, "Changed split")
    split = read_json(OUT/"split.json")
    session = Session()
    image = session.adopt(session.build(SOURCE.read_text(encoding="utf-8")))
    write_json(OUT/"image.json", image)
    state = native(session)
    calls = []

    @cache
    def select(options):
        args = linked([["edge", f"p{j}", *[f"n{x}" for x in row]] for j,*row in options])
        result = session.run([args])
        expected = next((f"p{j}" for j,a,b,c,d in options if
                         state[f"row.p{a}{b}"] == state[f"row.p{c}{d}"] == "open"), "accept")
        check(result["value"] == expected, "RCL vs SI")
        calls.append([args, expected, result["primitiveFuel"]])
        return expected if expected == "accept" else int(expected[1:])

    catalog = {b: [read(edges(b),1,None,p) for p in range(15)]
               for family in split["known"] for b in orbit(edges(family))}
    samples = list(cases(split))
    traces = []
    for i, (_, _, bits, k, changed) in enumerate(samples):
        graph = edges(bits)
        for mode in split["policies"]:
            for budget in split["budgets"]:
                trial = drive(decide(mode, catalog, select), lambda p: read(graph,k,changed,p),
                              range(15), budget)
                check(trial["status"] != "error", str(trial))
                traces.append([i, mode, budget, trial["status"], trial["value"],
                               [[p, v] for p,v,_,_ in trial["events"]], trial["cost"]])
    for file, value in [("samples",samples), ("traces",traces), ("calls",calls)]:
        write_json(OUT/f"{file}.json", value)
    report = audit()
    write_json(OUT/"report.json", report)
    print(report["status"], len(traces), report["budgets"]["15"]["degree"])


if __name__ == "__main__":
    run()

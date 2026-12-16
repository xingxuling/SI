"""Replay the finite root, meta and order equation cycle on SI's existing backend."""
from itertools import combinations, islice
import json

from si.__main__ import text, trace_result
from si.bridge import HERE, canonical, read_json, require, root, sha, write_json
from si.core import Session, compile_generated
from rl.e4_source import linked, list_items


EXAMPLES = HERE / "examples"
SOURCE = EXAMPLES / "equation-cycle.si"
CASES = EXAMPLES / "equation-cycle-cases.json"
REPORT = HERE / "evidence" / "equation-cycle.json"
IMAGE = HERE / "evidence" / "equation-machine.json"


def rows(pairs):
    return linked([["edge", x, y] for x, y in pairs])


def fragments(donors):
    return linked([["fragment", name, rows(left), rows(right)] for name, left, right in donors])


def ids(parts):
    return tuple(part[1] for part in list_items(parts, 5))


def integer(value):
    total = 0
    while value != "z":
        require(value[0] == "s", "SI_EQUATIONS", "Expected a natural cost")
        total += 1
        value = value[1]
    return total


def state(parts, observations):
    return ["state", parts, linked([key for key, _ in observations]),
            rows([(x, y) for x, targets in observations for y in targets]), "nil"]


def reference_map(donors):
    source = [(latent, x) for _, left, _ in donors for latent, x in left]
    target = [(latent, y) for _, _, right in donors for latent, y in right]
    return {(x, y) for a, x in source for b, y in target if a == b}


def reference_inverse(donors, observations):
    matches = {}
    for size in range(len(donors) + 1):
        for parts in combinations(donors, size):
            table = reference_map(parts)
            if all({y for x, y in table if x == key} == set(expected) for key, expected in observations):
                matches[tuple(name for name, _, _ in parts)] = sum(len(l) + len(r) for _, l, r in parts)
    return matches


def table_wire(value):
    return {(x, y) for _, x, y in list_items(value, 128)}


def run_cycle(session, seed):
    trace = trace_result(list(islice(session.demand("step", seed, fuel=1_000_000), 3)))
    require(trace["status"] == "HALTED" and 1 <= trace["steps"] <= 2,
            "SI_EQUATIONS", "Expected a fixed point, ambiguity or infeasibility within two advances")
    return trace


def run(session):
    program = text(SOURCE)
    inputs = read_json(CASES)
    donors = inputs["donors"]
    observations = inputs["observations"]
    holdout = inputs["heldout"]
    parts = fragments(donors)
    law = session.adopt(session.build(program))
    stage_input = state(parts, observations)
    explicit_inverse = session.run(stage_input[1:4], "inverse-machines", fuel=1_000_000)
    inverse = {ids(candidate): integer(cost)
               for _, cost, candidate in list_items(explicit_inverse["value"], 32)}
    oracle = reference_inverse(donors, observations)
    require(inverse == oracle, "SI_EQUATIONS", "The complete inverse image differs from subset enumeration")

    cycle = run_cycle(session, stage_input)
    recorded = cycle["trace"]
    require(cycle["steps"] == 2 and recorded[0][0] == "state" and recorded[1][1][0] == "fixed-point",
            "SI_EQUATIONS", "Contraction did not feed a new generation back into the same law")
    _, chosen, cost, final_table, history = recorded[-1][1]
    best = min(inverse.values())
    require(recorded[0][1] == chosen and inverse[ids(chosen)] == integer(cost) == best
            and [option for option, value in inverse.items() if value == best] == [ids(chosen)],
            "SI_EQUATIONS", "Selection differs from the strict independent minimum")
    all_states = set(table_wire(final_table))
    require(all_states == reference_map(donors), "SI_EQUATIONS", "Contraction changed the full relation")
    generation_record, = list_items(history, 2)
    roots = [root("si-equation-fragments", generation_record[i]) for i in (1, 2)]
    require(roots[0] != roots[1], "SI_EQUATIONS", "No change in generation")

    emitted = session.run([chosen], "emit-machine")
    lineage = {"ruleImage":law["imageRoot"],"donorForest":roots[1],"emission":emitted}
    image = compile_generated(session.backend, emitted["value"], lineage)
    repeat = compile_generated(session.backend, session.run([chosen], "emit-machine")["value"], lineage)
    require(image == repeat, "SI_EQUATIONS", "The fixed point emitted unstable code")
    parent_cost = integer(session.run([parts], "cost")["value"])
    predictions = {}
    for key, expected in [*observations, *holdout]:
        outcome = session.backend.run(image["artifact"], "predict", [key])
        require(set(list_items(outcome["value"], 128)) == set(expected),
                "SI_EQUATIONS", "The generated executable missed an observation")
        predictions[key] = {"input":key, "expected":expected, "execution":outcome}
    chosen_map = session.run([chosen], "mapping")
    parent_map = session.run([parts], "mapping")
    require(table_wire(chosen_map["value"]) == table_wire(parent_map["value"]) == all_states,
            "SI_EQUATIONS", "The two live mappings must agree at every input")

    controls = run_controls(session, law, donors, parts, observations, holdout)
    compare_basis = ablations(session, law, program, stage_input, cycle)
    session.adopt(law)
    write_json(IMAGE, image)
    result = {
        "status":"PASS_FINITE_EQUATION_CYCLE", "sourceSha256":sha(SOURCE), "casesSha256":sha(CASES),
        "domains":{"model":"finite synthetic machine", "hypotheses":2 ** len(donors),
                   "scope":"complete subset enumeration over the given donor forest"},
        "inverseImage":[{"donors":list(k),"cost":v} for k,v in sorted(inverse.items())],
        "inverseExecutionFuel":explicit_inverse["primitiveFuel"],
        "contraction":{"before":list(ids(parts)), "after":list(ids(chosen)), "beforeEdges":parent_cost,
                       "afterEdges":best, "beforeBytes":len(canonical(parts)), "afterBytes":len(canonical(chosen)),
                       "roots":roots, "wholeRelationPreserved":True, "secondGenerationFixedPoint":True,
                       "beforeMappingFuel":parent_map["primitiveFuel"], "afterMappingFuel":chosen_map["primitiveFuel"]},
        "execution":cycle, "emitted":{"imageRoot":image["imageRoot"],
                                    "generatorArtifactRoot":emitted["artifactRoot"],
                                    "artifactRoot":next(iter(predictions.values()))["execution"]["artifactRoot"],
                                    "generatedArtifactStable":True,
                                    "observed":[predictions[key] for key, _ in observations],
                                    "heldout":[predictions[key] for key, _ in holdout]},
        "controls":controls, "basis":compare_basis,
    }
    write_json(REPORT, result)
    return result


def run_controls(session, law, donors, parts, observations, holdout):
    weak = run_cycle(session, state(parts, observations[:1]))
    _, weak_parts, _, _, _ = weak["trace"][-1][1]
    key, correct = holdout[0]
    alternate = session.run([weak_parts], "emit-machine")
    weak_image = compile_generated(session.backend, alternate["value"])
    witness = session.backend.run(weak_image["artifact"], "predict", [key])
    require(set(list_items(witness["value"], 128)) != set(correct),
            "SI_EQUATIONS", "The insufficient-observation control should fail the holdout")

    infeasible = run_cycle(session, state(parts, [["a", ["impossible"]]]))
    require(infeasible["trace"][-1][1][0] == "no-solution"
            and not reference_inverse(donors, [["a", ["impossible"]]]),
            "SI_EQUATIONS", "A nonexistent inverse image must stop")
    clone = ["clone", *donors[-1][1:]]
    ambiguous_donors = [donors[-1], clone]
    tied = run_cycle(session, state(fragments(ambiguous_donors), observations[:1]))
    label, count, choices, _, _ = tied["trace"][-1][1]
    reference = reference_inverse(ambiguous_donors, observations[:1])
    require(label == "ambiguous" and integer(count) == min(reference.values()) and
            {ids(choice) for choice in list_items(choices, 5)} ==
            {k for k, v in reference.items() if v == min(reference.values())},
            "SI_EQUATIONS", "Equal minima must remain distinguishable")

    multi = [[*donors[-1][:2], [["shortcut-a","b"],["shortcut-a","c"],["shortcut-a","c"]]]]
    program = session.backend.run(law["artifact"], "emit-machine", [fragments(multi)])
    child = compile_generated(session.backend, program["value"])
    outcomes = session.backend.run(child["artifact"], "predict", ["a"])
    require(len(list_items(outcomes["value"], 128)) == 2
            and {("a", y) for y in list_items(outcomes["value"], 128)} == reference_map(multi),
            "SI_EQUATIONS", "The emitted mechanism discarded a distinct outcome or duplicated it")
    return {
        "weakObservations":{"status":"EXPECTED_HOLDOUT_FAILURE", "selected":list(ids(weak_parts)),
                            "heldout":key,"expected":correct,"execution":witness},
        "infeasible":{"status":"NO_SOLUTION","execution":infeasible},
        "tiedMinima":{"status":"AMBIGUOUS","execution":tied},
        "multiValued":{"status":"PRESERVED","execution":outcomes},
    }


def ablations(session, original, program, seed, cycle):
    variants = {
        "inlineDerivedMap": "(! join-r (! inverse-r $left) $right)",
        "omitInverse": "(! join-r $left $right)",
        "omitJoin": "(! inverse-r $left)",
    }
    results = {}
    original_call = "(! map-r $left $right)"
    require(program.count(original_call) == 1, "SI_EQUATIONS", "Ablation target must appear exactly once")
    for name, replacement in variants.items():
        variant = program.replace(original_call, replacement)
        session.adopt(session.build(variant))
        received = run_cycle(session, seed)
        equivalent = received["trace"] == cycle["trace"]
        require(equivalent == (name == "inlineDerivedMap") and
                (equivalent or received["trace"][-1][1][0] == "no-solution"),
                "SI_EQUATIONS", "Unexpected basis ablation outcome")
        results[name] = {"traceEqual":equivalent, "terminal":received["trace"][-1][1][0],
                         "sourceBytes":len(variant.encode("utf-8")), "primitiveFuel":received["primitiveFuel"]}
    session.adopt(original)
    return {"baselineBytes":len(program.encode("utf-8")), "baselineFuel":cycle["primitiveFuel"],
            "newKernelPrimitives":0, "variants":results}


def main():
    result = run(Session())
    print(json.dumps({"status":result["status"],"contraction":result["contraction"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

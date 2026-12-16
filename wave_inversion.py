"""Recover labeled graph-wave mechanisms and replay emitted executables."""
from fractions import Fraction
from itertools import combinations
import json
from math import factorial

from equation_cycle import integer
from four_equations import SEARCH_LAWS, items, matrix_value, names, nat, number, signed, vector
from si.__main__ import text
from si.bridge import HERE, canonical, read_json, require, root, sha, write_json
from si.core import Session, envelope, generated_rows, lower, parse, read_module
from rl.e4_source import check_source, linked


EXAMPLES = HERE / "examples"
OUT = HERE / "evidence"
CASE_FILE = EXAMPLES / "wave-inversion-cases.json"
SOURCE = EXAMPLES / "wave-inversion.si"
RUNNER = EXAMPLES / "wave-inversion-runner.si"
BASE = EXAMPLES / "four-equations.si"
ANCESTOR = EXAMPLES / "equation-cycle.si"
BOUNDARIES = ("periodic", "zero-end", "free-end")
COUPLINGS = (1, 2)
LINEAR = {"signed", "i-add", "i-mul", "dot", "matrix-apply"}
GRAPH = {"wave-graph", "links", "orient", "now-row", "prior-row", "diagonal", "weighted"}
RUN_LIBRARY = {"add", "multiply", "append"}


def check(condition, message):
    require(condition, "SI_WAVE_INVERSION", message)


def clauses(path, wanted):
    return [form for form in parse(text(path))[2:] if form[0] == "clause" and form[1] in wanted]


def compile_source(session, source, origin, parent=None):
    return envelope(source, session.backend.compile(source), parent=parent, origin=origin)


def build_inverter(session):
    definitions = [
        ["import", "relations"],
        *clauses(ANCESTOR, SEARCH_LAWS),
        *clauses(BASE, LINEAR | GRAPH),
        *parse(text(SOURCE))[2:],
    ]
    source = lower(["module", "inv-model", *definitions], session.forms)
    return session.adopt(compile_source(session, source, {"inputSources":{
        path.name:sha(path) for path in (SOURCE, BASE, ANCESTOR)
    }}))


def edge_key(order, boundary):
    pairs = list(zip(order, order[1:]))
    if boundary == "periodic":
        pairs.append((order[-1],order[0]))
    return tuple(sorted(tuple(sorted(pair)) for pair in pairs))


def independent_graphs(labels):
    """Enumerate undirected edge subsets, with degree and connectivity tests."""
    for size in (len(labels)-1, len(labels)):
        for edges in combinations(combinations(labels, 2), size):
            neighbors = {node:{b if a == node else a for a,b in edges if node in (a,b)} for node in labels}
            degrees = sorted(map(len, neighbors.values()))
            expected = [2]*len(labels) if size == len(labels) else [1,1]+[2]*(len(labels)-2)
            if degrees != expected:
                continue
            seen = {labels[0]}
            for _ in labels:
                seen |= {adjacent for node in seen for adjacent in neighbors[node]}
            if len(seen) == len(labels):
                yield tuple(sorted(tuple(sorted(edge)) for edge in edges)), size == len(labels)


def reference_matrix(labels, key):
    """Build a dense rational operator from an undirected graph and ghosts."""
    edges, boundary, factor = key
    weight = Fraction(factor, 2)
    rows = []
    for i,node in enumerate(labels):
        adjacent = {b if node == a else a for a,b in edges if node in (a,b)}
        effective_degree = len(adjacent) if boundary == "free-end" else 2
        current = [2-weight*effective_degree if i == j else weight*int(other in adjacent)
                   for j,other in enumerate(labels)]
        rows.append(current + [Fraction(-int(i == j)) for j in range(len(labels))])
    return rows


def multiply(matrix, vector_):
    return [sum(c*x for c,x in zip(row, vector_, strict=True)) for row in matrix]


def terms_of_model(model):
    return model[3], model[4], model[5]


def inventory(key):
    graph, boundary, factor = key
    return {"edges":[list(edge) for edge in graph],"boundary":boundary,"twiceCourantSquared":factor}


def catalog(session, labels):
    # Generate orders in SI and quotient orientation only in the evidence runner.
    orders = session.run([linked(labels)], "inv-permutations")
    unique_orders = {tuple(items(order)) for order in items(orders["value"])}
    check(len(unique_orders) == factorial(len(labels)), "SI did not generate every ordering")
    wire_labels = linked(labels)
    reference = {(edges,boundary,speed):reference_matrix(labels,(edges,boundary,speed))
                 for edges,ring in independent_graphs(labels)
                 for boundary in (("periodic",) if ring else ("zero-end","free-end"))
                 for speed in COUPLINGS}
    actual = {}
    for order in sorted(unique_orders):
        for boundary in BOUNDARIES:
            for factor in COUPLINGS:
                key = (edge_key(order,boundary),boundary,factor)
                if key in actual:
                    continue
                model = session.run([linked(order),wire_labels,boundary,signed(factor)],"inv-model")["value"]
                graph, _, _, _, matrix = model[1:]
                expected_forward = set(zip(order, order[1:]))
                if boundary == "periodic":
                    expected_forward.add((order[-1],order[0]))
                check({(a,b) for _,a,b in items(graph[2])} == expected_forward
                      and {(b,a) for _,a,b in items(graph[3])} == expected_forward and key in reference
                      and matrix_value(matrix) == [[2*c for c in row] for row in reference[key]],
                      "The candidate graph or matrix differs from the independent oracle")
                actual[key] = model
    check(actual.keys() == reference.keys(), "Graph inventories differ")
    return actual, reference, orders["primitiveFuel"]


def invert(session, models, reference, observed):
    samples = linked([["observation",vector(past),vector(now),vector(future)] for past,now,future in observed])
    candidates = {}
    fuel = 0
    for key,model in models.items():
        result = session.run([model,samples],"inv-observe")
        fuel += result["primitiveFuel"]
        if result["value"] == "true":
            candidates[key] = model
    expected = {key for key,matrix in reference.items()
                if all(multiply(matrix,now+past) == target for past,now,target in observed)}
    check(candidates.keys() == expected, "Complete wave inverse image differs")
    return candidates, fuel


def project_term(labels, key, slot):
    size = len(labels)
    edges, boundary, _ = key
    # E13 direction depends on which representative order was chosen. At a
    # witness row, a forward or backward term occupies a distinct column.
    # The oracle below tests the materialized directional matrices instead.
    if slot == "center":
        return [[int(i == j) for j in range(size)] + [0]*size for i in range(size)]
    if slot == "history":
        return [[0]*size + [int(i == j) for j in range(size)] for i in range(size)]
    degrees = {label:sum(label in edge for edge in edges) for label in labels}
    check(slot == "endpoints" and boundary != "periodic", "Unexpected diagonal channel")
    return [[int(i == j and degrees[labels[i]] == 1) for j in range(size)]+[0]*size for i in range(size)]


def minimum(session, labels, key, model):
    terms, stencil, target_matrix = terms_of_model(model)
    pool = session.run([terms,stencil], "inv-fuse")["value"]
    available = items(pool)
    feasible = session.run([pool,stencil],"inv-feasible",fuel=1_000_000)
    observed = {names(part):integer(cost) for _,cost,part in items(feasible["value"])}
    decision = session.run([terms,stencil],"inv-minimum",fuel=1_000_000)["value"]
    _, cost, selected = decision
    chosen, = items(selected)
    observed_size = integer(cost)

    expected = matrix_value(target_matrix)
    graph_edges = {slot:{(a,b) for _,a,b in items(model[1][k])}
                   for slot,k in (("forward",2),("backward",3))}
    axes = {}
    for slot in ("center","forward","backward","history","endpoints"):
        if slot in graph_edges:
            axes[slot] = [[int((a,b) in graph_edges[slot]) for b in labels]+[0]*len(labels) for a in labels]
        elif slot == "endpoints" and key[1] == "periodic":
            axes[slot] = [[0]*(2*len(labels)) for _ in labels]
        else:
            axes[slot] = project_term(labels,key,slot)

    def materialized(part):
        return [[sum(number(weight)*axes[slot][i][j] for _,_,slot,weight in part)
                 for j in range(2*len(labels))] for i in range(len(labels))]

    exact = {tuple(row[1] for row in part):len(part) for size in range(len(available)+1)
             for part in combinations(available,size) if materialized(part) == expected}
    check(observed == exact and observed_size == min(exact.values())
          and [tag for tag,value in exact.items() if value == observed_size] == [names(chosen)],
          "Compression differs from full-matrix subset enumeration")
    deletion_witnesses = []
    for removed in items(chosen):
        remaining = linked([term for term in items(chosen) if term != removed])
        candidate = session.run([remaining],"inv-coefficients")["value"]
        matrix = matrix_value(session.run([model[1],candidate],"inv-matrix")["value"])
        diff = next(((i,j,v,expected[i][j]) for i,row in enumerate(matrix)
                     for j,v in enumerate(row) if v != expected[i][j]), None)
        check(diff is not None, "A retained action was dispensable")
        deletion_witnesses.append({"removed":removed[1],"coordinate":list(diff[:2]),
                                   "altered":diff[2],"expected":diff[3]})
    result = {"subsets":2**len(available),"equivalent":sorted(observed),
              "parentTerms":len(items(terms)),"minimumTerms":observed_size,
              "parentBytes":len(canonical(terms)),"minimumBytes":len(canonical(chosen)),
              "chosen":list(names(chosen)),"deletionWitnesses":deletion_witnesses}
    return chosen, result


def emit(session, law, model, selected):
    result = session.run([model,selected],"inv-generation")["value"]
    check(result[:1] == ["halt"] and result[1][:1] == ["successor"], "The successor did not replay")
    successor = result[1]
    successor_model = ["model",*successor[1:]]
    check(session.run([successor_model,selected],"inv-generation")["value"] == result,
          "The successor is not stable under regenerating its operator")
    program = session.run([successor],"inv-emit")["value"]
    helper_forms = [
        *clauses(EXAMPLES/"relations.si", RUN_LIBRARY),
        *clauses(BASE, LINEAR), *clauses(SOURCE, {"inv-double"}), *parse(text(RUNNER))[2:],
    ]
    _, lowered = read_module(["module","advance-wave",*helper_forms],session.forms,{})
    code = ["rl4-source",program[1],linked([*lowered,*generated_rows(program[2])])]
    check_source(code)
    parent = root("si-wave-model",model)
    image = compile_source(session,code,{"parentModel":parent,"ruleImage":law["imageRoot"],
                                       "successor":root("si-wave-model",successor_model)})
    check(session.backend.run(image["artifact"],"recovered-matrix",[])["value"] == model[5],
          "Generated operator differs from its parent semantics")
    return image, parent, image["origin"]["successor"]


def decode(frame):
    _, scale, past, now = frame
    denominator = 2**integer(scale)
    return [[Fraction(number(value),denominator) for value in items(vector_)] for vector_ in (past,now)]


def replay(session, image, config, independent):
    past, now = config["past"], config["now"]
    state = ["dyadic","z",vector(past),vector(now)]
    tape = []
    for _ in range(config["steps"]):
        target = multiply(independent,now+past)
        advanced = session.backend.run(image["artifact"],"advance-wave",[state])
        backward = session.backend.run(image["artifact"],"rewind-wave",[advanced["value"]])
        check(decode(advanced["value"]) == [now,target] and decode(backward["value"]) == [past,now],
              "Generated forward or backward propagation differs from the rational oracle")
        tape.append({"next":[str(value) for value in target],"forwardFuel":advanced["primitiveFuel"],
                     "backwardFuel":backward["primitiveFuel"]})
        state = advanced["value"]
        past,now = now,target
    return tape


def compare_boundaries(session, labels, models):
    results = []
    for speed, minima in ((2,(3,3,4)), (1,(4,4,5))):
        for boundary, expected in zip(BOUNDARIES,minima,strict=True):
            key = (edge_key(labels,boundary),boundary,speed)
            _, receipt = minimum(session,labels,key,models[key])
            check(receipt["minimumTerms"] == expected, "A controlled boundary changed the expected minimum")
            results.append({"family":inventory(key),"minimum":receipt})
    return results


def run(session):
    config = read_json(CASE_FILE)
    labels = config["vertices"]
    law = build_inverter(session)
    models, reference, generation_fuel = catalog(session, labels)
    receipts = []
    for case in config["cases"]:
        options, inverse_fuel = invert(session,models,reference,case["window"])
        spec = case["reference"]
        expected = (edge_key(spec["order"],spec["boundary"]),spec["boundary"],spec["twiceCourantSquared"])
        check(set(options) == {expected}, "The independent blind waveform did not identify a unique mechanism")
        model = options[expected]
        chosen, minimum_report = minimum(session, labels, expected, model)
        image, parent, child = emit(session, law, model, chosen)
        check(parent != child, "Contraction produced no new generation")
        forward_backward = replay(session,image,case["replay"],reference[expected])
        filename = f"wave-recovered-{case['id']}.json"
        write_json(OUT/filename,image)
        receipts.append({"id":case["id"],"inverse":"UNIQUE","recovered":inventory(expected),
                         "numeratorMatrix":matrix_value(model[5]),"denominator":2,
                         "searchFuel":inverse_fuel,"minimum":minimum_report,
                         "generation":{"parent":parent,"successor":child,"image":filename,
                                       "imageRoot":image["imageRoot"],"sha256":sha(OUT/filename),
                                       "stableOnRebuild":True},
                         "independentReplay":forward_backward})

    ambiguous, _ = invert(session,models,reference,config["ambiguousWindow"])
    refined, _ = invert(session,models,reference,config["ambiguousWindow"]+config["cases"][0]["window"])
    inconsistent, _ = invert(session,models,reference,config["inconsistentWindow"])
    check(len(ambiguous) > 1 and len(refined) == 1 and not inconsistent,
          "Expected ambiguity, its resolution, and an empty inverse image")
    report = {"status":"PASS_BOUNDED_WAVE_INVERSION", "newKernelPrimitives":0,
              "candidateCount":len(models),"orderingFuel":generation_fuel,"lawRoot":law["imageRoot"],
              "inputSha256":sha(CASE_FILE),"cases":receipts,
              "fixedOrderBoundaryComparison":compare_boundaries(session,labels,models),
              "controls":{"ambiguous":[inventory(key) for key in sorted(ambiguous)],
                          "refined":[inventory(key) for key in sorted(refined)],
                          "inconsistent":"NO_SOLUTION"}}
    write_json(OUT/"wave-inversion.json", report)
    return report


def main():
    report = run(Session())
    print(json.dumps({"status":report["status"],"candidates":report["candidateCount"],
                      "ambiguous":len(report["controls"]["ambiguous"]),
                      "models":[{"id":c["id"],"minimumTerms":c["minimum"]["minimumTerms"]} for c in report["cases"]]}))


if __name__ == "__main__":
    main()

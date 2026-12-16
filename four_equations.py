"""Execute the discrete periodic wave and contract its exact SI operator."""
from itertools import combinations, islice
import json

from equation_cycle import integer
from si.__main__ import text, trace_result
from si.bridge import HERE, canonical, read_json, require, sha, write_json
from si.core import Session, compile_generated, envelope, lower, parse
from rl.e4_source import linked, list_items


SOURCE = HERE / "examples/four-equations.si"
CASE_FILE = HERE / "examples/four-equations-cases.json"
BASE = HERE / "examples/equation-cycle.si"
REPORT = HERE / "evidence/four-equations.json"
IMAGE = HERE / "evidence/wave-stencil.json"
SEARCH_LAWS = {
    "subsets", "with-and-without", "prepend-part", "count", "compare",
    "minima", "compare-best", "retain-best",
}


def nat(value):
    result = "z"
    for _ in range(value):
        result = ["s", result]
    return result


def signed(value):
    return ["int", nat(max(value, 0)), nat(max(-value, 0))]


def number(value):
    tag, positive, negative = value
    require(tag == "int" and (positive == "z" or negative == "z"),
            "SI_FOUR_EQUATIONS", "Expected a canonical signed coefficient")
    return integer(positive) - integer(negative)


def items(value):
    return list_items(value, 128)


def vector(values):
    return linked([signed(value) for value in values])


def matrix_value(value):
    return [[number(entry) for entry in items(row)] for row in items(value)]


def require_result(condition, description):
    require(condition, "SI_FOUR_EQUATIONS", description)


def build_law(session):
    definition = parse(text(SOURCE))
    old_rows = parse(text(BASE))[2:]
    borrowed = [row for row in old_rows if row[0] == "import" or row[1] in SEARCH_LAWS]
    source = lower([*definition[:2], *borrowed, *definition[2:]], session.forms)
    result = session.backend.compile(source)
    return session.adopt(envelope(source, result, origin={
        "waveLaw":sha(SOURCE), "threeEquationLaw":sha(BASE), "borrowed":sorted(SEARCH_LAWS),
    }))


def laplacian_oracle(size):
    """Derive 2I-D+A and -I from an undirected cycle edge list."""
    edges = {frozenset((i, (i+1) % size)) for i in range(size)}
    adjacency = [[int(i != j and frozenset((i,j)) in edges) for j in range(size)] for i in range(size)]
    return [[int(i == j)*(2-sum(row)) + adj for j,adj in enumerate(row)] +
            [-int(i == j) for j in range(size)] for i,row in enumerate(adjacency)]


def candidate_oracle(size):
    """Enumerate possible descriptions on a dense matrix, independently of coefficient folding."""
    contributions = {
        "time-center":("now", 0, 2),
        "laplace-diagonal":("now", 0, -2),
        "laplace-right":("now", 1, 1),
        "laplace-left":("now", -1, 1),
        "time-history":("prior", 0, -1),
    }
    expected = laplacian_oracle(size)
    survivors = set()
    for count in range(len(contributions) + 1):
        for candidate in combinations(contributions, count):
            matrix = [[0] * (2*size) for _ in range(size)]
            for term in candidate:
                channel, position, weight = contributions[term]
                for i,row in enumerate(matrix):
                    row[(i+position) % size + (size if channel == "prior" else 0)] += weight
            if matrix == expected:
                survivors.add(candidate)
    return survivors


def names(terms):
    return tuple(row[1] for row in items(terms))


def sample_trajectory(session, case, stencil):
    vertices = case["vertices"]
    size = len(vertices)
    require_result(3 <= size <= 8 and len(set(vertices)) == size, "Expected a simple cycle")
    graph = session.run([linked(vertices), "periodic"], "wave-graph")["value"]
    expected_edges = {(label, vertices[(i+1) % size]) for i,label in enumerate(vertices)}
    require_result({(a,b) for _,a,b in items(graph[2])} == expected_edges
                   and {(b,a) for _,a,b in items(graph[3])} == expected_edges,
                   "Successor and predecessor do not match the held-out ring")
    matrix = session.run([graph,stencil], "dense-wave")["value"]
    expected_matrix = laplacian_oracle(size)
    require_result(matrix_value(matrix) == expected_matrix, "Wave matrix failed the graph Laplacian reference")
    basis_fuel = 0
    for column in range(2*size):
        got = session.run([matrix,vector([int(i == column) for i in range(2*size)])], "matrix-apply")
        require_result([number(v) for v in items(got["value"])] == [r[column] for r in expected_matrix],
                       "Execution on a basis vector differs")
        basis_fuel += got["primitiveFuel"]

    prior, current = case["prior"], case["now"]
    frame = ["history", vector(prior), vector(current)]
    trace = []
    for _ in range(case["steps"]):
        expected = [current[(i-1) % size] + current[(i+1) % size] - prior[i] for i in range(size)]
        forward = session.run([matrix,frame], "wave-forward")
        reverse = session.run([matrix,forward["value"]], "wave-inverse")
        require_result(forward["value"] == ["history",vector(current),vector(expected)]
                       and reverse["value"] == frame, "Held-out propagation or time inversion differs")
        trace.append({"value":expected,"forwardFuel":forward["primitiveFuel"],"inverseFuel":reverse["primitiveFuel"]})
        frame = forward["value"]
        prior, current = current, expected
    def impulse(position):
        return vector([int(i == position % size) for i in range(size)])

    modes = []
    for direction in (-1, 1):
        frame = ["history", impulse(0), impulse(direction)]
        for tick in range(2, size+2):
            frame = session.run([matrix, frame], "wave-forward")["value"]
            require_result(frame == ["history",impulse(direction*(tick-1)),impulse(direction*tick)],
                           "A periodic traveling wave changed profile")
        modes.append({"direction":direction,"period":size,"checkedAdvances":size})
    return {"sites":size,"executedBasisInputs":2*size,"basisFuel":basis_fuel,
            "trajectory":trace,"periodicModes":modes}


def deletion_witnesses(session, graph, matrix, terms):
    expected = matrix_value(matrix)
    results = []
    for deleted in items(terms):
        remaining = linked([term for term in items(terms) if term != deleted])
        altered = session.run([remaining], "coefficients")["value"]
        actual = matrix_value(session.run([graph,altered], "dense-wave")["value"])
        witness = next(((i,j,value,expected[i][j]) for i,row in enumerate(actual)
                        for j,value in enumerate(row) if value != expected[i][j]), None)
        require_result(witness is not None, "Unexpected equivalent single deletion")
        results.append({"deleted":deleted[1],"matrixEntry":list(witness[:2]),
                        "actual":witness[2],"expected":witness[3]})
    return results


def controls(session, nodes, graph, matrix, stencil, original, reduced):
    # Cut only the wrap edge, leaving the omitted neighbor at zero.
    opened = session.run([linked(nodes), "open-zero"], "wave-graph")["value"]
    broken = session.run([opened, stencil], "dense-wave")["value"]
    pulse = ["history", vector([0]*len(nodes)), vector([0]*(len(nodes)-1)+[1])]
    before = session.run([matrix,pulse], "wave-forward")
    after = session.run([broken,pulse], "wave-forward")
    before_at_start = number(items(before["value"][2])[0])
    after_at_start = number(items(after["value"][2])[0])
    require_result((before_at_start,after_at_start) == (1,0), "Cutting the ring lost no boundary interaction")
    return {"cutWrap":{"periodicAtFirst":before_at_start,"openZeroAtFirst":after_at_start},
            "expandedTermDeletions":deletion_witnesses(session, graph, matrix, original),
            "minimumTermDeletions":deletion_witnesses(session, graph, matrix, reduced)}


def run(session):
    config = read_json(CASE_FILE)
    nodes = config["contractOn"]
    law = build_law(session)
    initial = session.run([linked(nodes)], "initial-wave")["value"]
    _, graph, terms, stencil, matrix, _ = initial
    require_result(matrix_value(matrix) == laplacian_oracle(len(nodes)), "Discrete string law differs on training ring")
    search = session.run([terms, stencil], "equivalent-subsets", fuel=1_000_000)
    matches = {names(candidate):integer(cost) for _,cost,candidate in items(search["value"])}
    require_result(set(matches) == candidate_oracle(len(nodes)), "Equivalent descriptions differ from the dense oracle")
    cycle = trace_result(list(islice(session.demand("contract-wave", initial, fuel=1_000_000), 3)))
    require_result(cycle["steps"] == 2 and cycle["trace"][-1][0] == "halt"
                   and cycle["trace"][-1][1][0] == "fixed-wave", "Expected a strict contraction and a fixed point")
    _, reduced, selected_stencil, lineage = cycle["trace"][-1][1]
    minimum = min(matches.values())
    require_result(minimum == len(items(reduced)) and [k for k,v in matches.items() if v == minimum] == [names(reduced)]
                   and cycle["trace"][0][2] == reduced and selected_stencil == stencil,
                   "Minimum or feedback into the second cycle differs")
    report_controls = controls(session, nodes, graph, matrix, stencil, terms, reduced)
    generated = session.run([selected_stencil], "emit-stencil")
    image = compile_generated(session.backend, generated["value"], {"lawImage":law["imageRoot"],"lineage":lineage})
    result = session.backend.run(image["artifact"], "wave-stencil", [])
    require_result(result["value"] == stencil, "Generated stencil did not execute")
    traces = [sample_trajectory(session, case, result["value"]) for case in config["heldout"]]
    write_json(IMAGE, image)
    evidence = {"status":"PASS_DISCRETE_FOUR_EQUATIONS", "lawRoot":law["imageRoot"],
                "sourceSha256":sha(SOURCE), "casesSha256":sha(CASE_FILE),
                "cycle":cycle, "newKernelPrimitives":0,
                "search":{"subsets":2**len(items(terms)), "equivalent":[{"terms":list(k),"count":v}
                           for k,v in sorted(matches.items())], "minimum":minimum,"searchFuel":search["primitiveFuel"]},
                "representation":{"beforeTerms":len(items(terms)), "afterTerms":len(items(reduced)),
                                  "beforeBytes":len(canonical(terms)), "afterBytes":len(canonical(reduced))},
                "model":"classical periodic free-wave sector, centered differences at squared Courant number one",
                "generated":{"imageRoot":image["imageRoot"],"execution":result},
                "witnesses":report_controls, "heldout":traces}
    write_json(REPORT, evidence)
    return evidence


def main():
    receipt = run(Session())
    print(json.dumps({"status":receipt["status"],"representation":receipt["representation"],
                      "subsets":receipt["search"]["subsets"],"basisInputs":sum(
                          row["executedBasisInputs"] for row in receipt["heldout"])}))


if __name__ == "__main__":
    main()

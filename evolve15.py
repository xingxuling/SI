"""Grow an executable SI observation policy for the existing 54 wave mechanisms."""
from collections import Counter, defaultdict
from itertools import combinations, combinations_with_replacement
import json

from equation_cycle import integer
from four_equations import nat, matrix_value
from si.bridge import HERE, read_json, write_json, sha, canonical, require
from si.core import Session, generated_rows, read_module, envelope, parse
from rl.e4_source import linked, check_source
from wave_inversion import build_inverter, catalog, clauses, inventory, ANCESTOR, CASE_FILE

OUT = HERE / "evidence" / "evolution15"
RULE = HERE / "examples" / "evolve15.si"
ROUNDS = 15


def check(ok, message):
    require(ok, "SI_EVOLUTION", message)


def link(session, program, parent):
    definitions = clauses(ANCESTOR, {"compare"})
    definitions.extend(parse(RULE.read_text(encoding="utf-8"))[2:])
    _, fixed = read_module(["module", "ask", *definitions], session.forms, {})
    fallback = ["clause","ask",linked([["p-var","path"]]),["e-lit","stop"]]
    code = ["rl4-source", "ask", linked([*fixed, *generated_rows(program[2]),fallback])]
    check_source(code)
    return envelope(code, session.backend.compile(code), parent=parent, origin={"generator":sha(RULE)})


def execute(session, image, entry, args):
    return session.backend.run(image["artifact"], entry, args, fuel=2_000_000)


def partition(session, image, responses, policy):
    leaves = defaultdict(list)
    calls = 0
    for index, response in enumerate(responses):
        path = "start"
        for _ in range(len(policy)+1):
            name = execute(session, image, "ask", [path])["value"]
            check(name == policy.get(tuple_path(path), "stop"), "Compiled probe path differs")
            if name == "stop":
                leaves[tuple_path(path)].append(index)
                break
            calls += 1
            path = ["answer", response[name], path]
        else:
            raise RuntimeError("Policy exceeded its generation depth")
    return dict(leaves), calls


def tuple_path(path):
    if path == "start":
        return ()
    return tuple_path(path[2]) + (path[1],)


def wire_path(path):
    result = "start"
    for item in path:
        result = ["answer",item,result]
    return result


def stats(leaves):
    sizes = [len(group) for group in leaves.values()]
    return {"leaves":len(sizes), "unique":sizes.count(1), "worst":max(sizes),
            "unresolvedPairs":sum(n*(n-1)//2 for n in sizes)}


def fixed_baselines(responses, probes, depth):
    results = []
    for budget in range(1,depth+1):
        alternatives = []
        for tests in combinations(probes,budget):
            leaves = defaultdict(list)
            for k, response in enumerate(responses):
                leaves[tuple(response[name] for name in tests)].append(k)
            alternatives.append({**stats(leaves),"tests":list(tests)})
        best = min(alternatives,key=lambda a:(a["worst"],a["unresolvedPairs"]))
        results.append({"budget":budget,"tested":len(alternatives),"best":best})
    return results


def run():
    OUT.mkdir(exist_ok=True)
    session = Session()
    build_inverter(session)
    labels = read_json(CASE_FILE)["vertices"]
    models, reference, _ = catalog(session, labels)
    probes = {f"pulse-{labels[j]}-read-{labels[i]}":(i,j)
              for i,j in combinations_with_replacement(range(len(labels)),2)}
    predictions, independent = [], []
    keys = sorted(models)
    for key in keys:
        matrix = matrix_value(models[key][5])
        predictions.append({name:f"r{matrix[i][j]}" for name,(i,j) in probes.items()})
        # Independent, unseen amplitude -4. Normalize readings back to the two-unit scale.
        independent.append({name:f"r{(-4*reference[key][i][j])/(-2)}" for name,(i,j) in probes.items()})
    check(predictions == independent, "Impulse responses differ from the rational reference")
    seed = ["program","ask",linked([["decl","genome",["params"],"nil"]])]
    current = session.adopt(link(session,seed,None))
    policy = {}
    groups, _ = partition(session,current,independent,policy)
    report = {"initial":stats(groups),"catalog":[inventory(key) for key in keys],"rounds":[],
              "source":sha(RULE),"probes":list(probes)}
    write_json(OUT/"g00.json",current)
    for iteration in range(1,ROUNDS+1):
        leaves = linked([["leaf",nat(len(group)),wire_path(path)] for path,group in sorted(groups.items())])
        focus = execute(session,current,"biggest",[leaves])
        _, count, path = focus["value"]
        branch = tuple_path(path)
        subset = groups[branch]
        check(len(subset) == integer(count) == max(map(len,groups.values())), "Leaf selection differs")
        features = linked([["probe",name,linked([predictions[k][name] for k in subset])] for name in probes])
        proposed = execute(session,current,"propose",[focus["value"],features])
        check(proposed["value"] != "stalled","No informative split remains")
        child = link(session,proposed["value"],current["imageRoot"])
        selected = execute(session,child,"ask",[path])["value"]
        scores = {name:max(Counter(independent[k][name] for k in subset).values()) for name in probes}
        check(selected == min(scores,key=scores.get), "Selected probe differs from independent minimax")
        next_policy = {**policy,branch:selected}
        next_groups, calls = partition(session,child,independent,next_policy)
        expected = defaultdict(list)
        for old, members in groups.items():
            for k in members:
                destination = old+(independent[k][selected],) if old == branch else old
                expected[destination].append(k)
        check(next_groups == expected, "A previous branch regressed")
        before, after = stats(groups), stats(next_groups)
        check(after["unresolvedPairs"] < before["unresolvedPairs"], "No measurable gain")
        current = session.adopt(child)
        policy, groups = next_policy, next_groups
        write_json(OUT/f"g{iteration:02}.json",current)
        report["rounds"].append({"generation":iteration,"parent":current["parent"],"root":current["imageRoot"],
             "path":list(branch),"selected":selected,"scores":scores,"before":before,"after":after,
             "queriesAcross54":calls,"generationFuel":focus["primitiveFuel"]+proposed["primitiveFuel"],
             "sourceBytes":len(canonical(current["source"]))})
    report["final"] = stats(groups)
    report["fixedBaselines"] = fixed_baselines(independent,probes,max(map(len,groups)))
    report["groups"] = [{"answers":list(path),"catalogIndices":group} for path,group in sorted(groups.items())]
    report["status"] = "PASS_BOUNDED"
    write_json(OUT/"report.json",report)
    print(json.dumps([report["initial"],report["final"]]))


def verify_chain():
    report = read_json(OUT/"report.json")
    session = Session()
    previous = session.adopt(read_json(OUT/"g00.json"))
    check(len(report["rounds"]) == ROUNDS,"Incomplete lineage")
    for i,row in enumerate(report["rounds"],1):
        current = session.adopt(read_json(OUT/f"g{i:02}.json"))
        check(current["parent"] == row["parent"] == previous["imageRoot"]
              and row["root"] == current["imageRoot"],"Invalid parent or image")
        check(session.run([wire_path(row["path"])],"ask")["value"] == row["selected"],
              "Reopened child failed to execute")
        previous = current
    for _ in range(ROUNDS):
        session.rollback()
    check(session.current["imageRoot"] == report["rounds"][0]["parent"],"Failed to return to seed")
    return sha(OUT/"report.json")


if __name__ == "__main__":
    run()
    print(verify_chain())

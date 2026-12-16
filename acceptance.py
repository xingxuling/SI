"""Replay SI E1-E8 and write reproducible evidence beside the reports."""
from copy import deepcopy
from itertools import islice, product
import json
import sys

from si import reference
from equation_cycle import run as run_equation_cycle
from four_equations import run as run_four_equations
from wave_inversion import run as run_wave_inversion
from si.__main__ import circle, make_machine, shapes, text, trace_result
from si.bridge import HERE, Backend, Rejected, canonical, order, read_json, root, sha, write_json
from si.core import Session, compile_generated, parse, plain
from rl.code import Function, execute as run_reification, reify
from rl.e4_source import linked

OUT = HERE / "evidence"
EXAMPLES = HERE / "examples"


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def refuses(action, code):
    try:
        action()
    except Rejected as error:
        check(error.code == code, f"Expected {code}, got {error.code}")
        return error.code
    raise RuntimeError(f"Expected refusal {code}")


def rows(pairs):
    return linked([["edge", a, b] for a, b in sorted(pairs)])


def as_set(value):
    result = set()
    while value != "nil":
        check(value[:1] == ["cons"] and value[1][:1] == ["edge"], "Malformed relation")
        _, (_, a, b), value = value
        result.add((a, b))
    return frozenset(result)


def E1(s):
    s.adopt(s.build(text(EXAMPLES / "demo.si")))
    check(s.surface == ["surface", ["form", "点", "quote"], ["form", "圆", "closure"],
                        ["form", "典", "clause"], ["form", "接", "join"]], "Bad generated roles")
    second = s.backend.run(s.boot["artifact"], "make-surface", ["q", "loop", "law", "link"])
    check(second["value"][1:] == [["form","q","quote"],["form","loop","closure"],
                                ["form","law","clause"],["form","link","join"]], "Surface names are baked")
    world = s.evaluate("(点 (world (machine root) time))")
    composition = s.evaluate("(接 (cons (edge a b) nil) (cons (edge b c) nil))")
    bounded = circle(s, "(圆 toggle on)", 3)
    check(world["value"] == ["world", ["machine","root"], "time"]
          and as_set(composition["value"]) == {("a","c")}
          and bounded["trace"] == ["off","on","off"], "The four generated roles did not execute")
    return {"status": "PASS_CANDIDATE", "surface": s.surface, "relabeled": second, "point": world,
            "join": composition, "lazyCircle": bounded, "originalTenGenerativeUnits": "BLOCKED_SOURCE"}


def E2(s, holdout):
    cases = []
    for a, b in holdout["arithmetic"]:
        args = [reference.nat(a), reference.nat(b)]
        for name, value in (("add", a+b), ("multiply", a*b)):
            result = s.run(args, name)
            check(result["value"] == reference.nat(value), f"Bad {name}")
            cases.append({"input": [a,b], "entry": name, "expected": value, "execution": result})
    boolean = [s.run(["true","true"], "both")["value"], s.run(["false","true"], "both")["value"]]
    check(boolean == ["true","false"], "Bad derived logic")
    countdown = circle(s, "(圆 countdown (s (s (s z))))", 4)
    check(countdown["status"] == "HALTED" and countdown["trace"][-1] == ["halt","z"], "Countdown did not stop")
    minimal = s.build("(module twice (clause add (z $y) $y) (clause add ((s $x) $y) (s (! add $x $y)))"
                      " (clause twice ($v) (! add $v $v)))")
    reference_stack = s.backend.run_stack(minimal["source"], [["s","z"]])
    check(reference_stack["run"]["value"] == reference.nat(2), "Stage 3 stack route differs")
    check(s.backend.run(minimal["artifact"],"twice",[["s","z"]])["value"] == reference_stack["run"]["value"],
          "RL E13 register and Stage 3 stack routes differ")
    return {"status": "PASS_BOUNDED", "arithmetic": cases, "boolean": boolean, "closure": countdown,
            "stage3Compatibility": {"sourceRoot": reference_stack["compile"]["sourceRoot"],
                                    "artifactRoot": reference_stack["compile"]["artifactRoot"],
                                    "value": reference_stack["run"]["value"],
                                    "execution": reference_stack["run"]["transitions"]}}


def E3(s, holdout):
    compiled = s.build(text(EXAMPLES / "synthesis.si"))
    observations = [["obs","A","B",["pair","B","A"]],["obs","B","A",["pair","A","B"]]]
    hypotheses = {"direct": lambda x,y:["pair",x,y], "swap":lambda x,y:["pair",y,x],
                  "first-twice":lambda x,y:["pair",x,x]}
    survivors = [k for k,f in hypotheses.items() if all(f(x,y)==out for _,x,y,out in observations)]
    check(len(survivors) == 1, "Underdetermined training")
    result = s.backend.run(compiled["artifact"], "recover", ["new-map", linked(observations)])
    child = compile_generated(s.backend, result["value"], {"generator": compiled["imageRoot"], "observations": observations})
    values = [s.backend.run(child["artifact"], "new-map", args) for args in holdout["synthesis"]]
    for args, actual in zip(holdout["synthesis"], values, strict=True):
        check(actual["value"] == hypotheses[survivors[0]](*args), "Independently selected template differs")
    ambiguous = linked([["obs","A","A",["pair","A","A"]]]*2)
    reject = s.backend.run(compiled["artifact"], "recover", ["new-map", ambiguous])["value"]
    check(reject == "ambiguous", "Equal input slots do not identify a template")
    unrelated = linked([["obs","A","B",["pair","C","D"]],["obs","B","A",["pair","D","C"]]])
    outside = s.backend.run(compiled["artifact"], "recover", ["new-map", unrelated])["value"]
    check(outside == "outside-family", "Unsupported observations were silently accepted")
    inverse = s.run([rows({("a","u"),("b","u")}),"u"], "preimage")
    check(as_set(inverse["value"]) == {("answer","a"),("answer","b")}, "Inverse lost a preimage")
    empty = s.run([rows({("a","u")}),"missing"], "preimage")
    check(empty["value"] == "nil", "Inverse fabricated a witness")
    write_json(OUT / "synthesized-image.json", child)
    return {"status": "PASS_FINITE_SEARCH", "independentSurvivors": survivors, "generation": result,
            "heldout": values, "controls": [reject,outside], "preimages": inverse}


def E4(s):
    original = s.current
    generator = s.build(text(EXAMPLES / "extension.si"))
    alias = "验"
    before = s.evaluate("(验 (ok R))")
    child = s.extend(generator, "derive-extension", [alias,"classify-new","accepted","refused"])
    after = [s.evaluate(v) for v in ("(验 (ok R))","(验 (other M))")]
    check(before["value"] == [alias,["ok","R"]]
          and [v["value"] for v in after] == [["classified","accepted","R"],["classified","refused",["other","M"]]],
          "Generated syntax did not execute generated semantics")
    rollback = s.rollback()
    check(rollback == original and s.evaluate("(验 (ok R))")["value"] == before["value"], "Rollback changed parent behavior")
    forged = deepcopy(child)
    forged["compileFuel"] += 1
    forged["imageRoot"] = root("si-image", {key: val for key,val in forged.items() if key != "imageRoot"})
    replayControl = refuses(lambda: s.adopt(forged), "SI_IMAGE")
    again = s.extend(generator, "derive-extension", [alias,"classify-new","accepted","refused"])
    check(again == child, "Extension result is not replayable")
    s.rollback()
    source = ["N","R","M"]
    g = [shapes(n,m,source, "M") for n,m in (("g1","织"),("g2","织"),("g2","映"),("g2","接"),("g3","接"))]
    check([v["status"] for v in g] == ["UNRESOLVED","NORMAL_FORM","NORMAL_FORM","UNRESOLVED","NORMAL_FORM"]
          and g[1]["value"] == g[4]["value"], "Historical adoption did not execute in SI")
    write_json(OUT / "generated-extension.json", child)
    return {"status": "PASS_ADDITIVE", "before": before, "after": after, "child": child["imageRoot"],
            "rollback": rollback["imageRoot"], "replayed": True, "receiptTamper":replayControl, "inheritedG1G2G3": g}


def E5(s):
    classic = read_json(EXAMPLES / "unary-turing.json")
    point_loop = {"format": classic["format"], "initial": ["cfg","leftward","nil","right","nil"],
                  "transitions": [["move","leftward","right","left","left","leftward"],
                                  ["move","leftward","blank","end","stay","done"],["halt-state","done"]]}
    recipe = s.build("(module define-machine (clause define-machine ($payload)"
                     " (cons (move open zero $payload stay closed) (cons (halt-state closed) nil))))")
    emitted = s.backend.run(recipe["artifact"], "define-machine", ["one"])
    from rl.e4_source import list_items
    law_loop = {"format": classic["format"], "initial": ["cfg","open","nil","zero","nil"],
               "transitions": list_items(emitted["value"], 8)}
    results = {}
    for label, spec in (("turing-unary",classic),("point-circle-connect",point_loop),
                        ("law-circle-connect",law_loop)):
        image = s.adopt(make_machine(s, spec))
        trace = trace_result(list(islice(s.demand("step", spec["initial"]), 12)))
        check(trace["trace"] == reference.reference_tape(spec,12) and trace["status"] == "HALTED",
              f"Machine divergence {label}")
        paused = trace_result(list(islice(s.demand("step", spec["initial"]), 1)))
        check(paused["status"] == "PAUSED_BUDGET" and paused["trace"] == trace["trace"][:1], "Demand overran budget")
        write_json(OUT / (label + "-machine.json"), image)
        results[label] = {"trace": trace, "imageRoot": image["imageRoot"],
                          "classification": "traditional-tm" if label=="turing-unary" else "candidate-model"}
    return {"status": "PASS_FINITE_MACHINES", "models": results, "generatedTransition": emitted,
            "tenMathematicsMachineDerivation": "BLOCKED_SOURCE"}


def E6(s, holdout):
    s.adopt(s.build(text(EXAMPLES / "demo.si")))
    outputs = {}
    for domain, (a,b,c) in holdout["domains"].items():
        left, right = frozenset({(a,b)}), frozenset({(b,c)})
        result = s.run([rows(left),rows(right)],"join-r")
        converse = s.run([result["value"]],"inverse-r")
        inverse_map = s.run([rows(left),rows({(a,c)})],"map-r")
        check(as_set(result["value"]) == reference.join(left,right)
              and as_set(converse["value"]) == {(c,a)}
              and as_set(inverse_map["value"]) == {(b,c)}, f"Relational transfer failed in {domain}")
        before_edges, after_edges = {(a,b),(b,c)}, {(a,c),(b,c)}
        patch = s.run([rows(before_edges), rows(after_edges)],"structural-diff")
        repaired = s.run([rows(before_edges), patch["value"]],"repair")
        check(as_set(repaired["value"]) == after_edges and
              as_set(patch["value"][1]) == {(a,b)} and as_set(patch["value"][2]) == {(a,c)}, "Repair differs")
        outputs[domain] = {"join":result,"inverse":converse,"mapping":inverse_map,"difference":patch,"repair":repaired}
    original = order.Order.parse({"objects":["a","b","c"],"labels":[0,1],"less":[[0,1]],
                                   "rank":{"a":0,"b":0,"c":1},"transitions":[["a","c"]]})
    converted, report = order.regrade(original, {"labels":[0,1],"less":[[0,1]],
                          "rank":{"a":0,"b":1,"c":0},"rankOnly":False})
    before, after = order.advance(original,"a","c"), order.advance(converted,"a","c")
    check([before["status"],after["status"]] == ["ADVANCED","FLAT"], "Rank change is not observable")
    image = reify(Function.parse({"domain":["a","b"],"codomain":["u"],"table":{"a":"u","b":"u"}}))
    check(run_reification(image,"b")["value"] == "u", "Inherited reified code did not run")
    return {"status": "PASS_FINITE_MODELS", "models": outputs, "rankBefore": before, "rankAfter": after,
            "rankWitness": report, "reification": image, "empiricalWorldValidation": "NOT_RUN"}


def E7(s):
    elements = list(product("ab", repeat=2))
    universe = [frozenset(e for i,e in enumerate(elements) if mask & 1<<i) for mask in range(16)]
    fuel = 0
    byte_cost = 0
    for a,b in product(universe,repeat=2):
        result = s.run([rows(a),rows(b)],"join-r")
        check(as_set(result["value"]) == reference.join(a,b), "Exhaustive finite join mismatch")
        fuel += result["primitiveFuel"]
        byte_cost += len(canonical(result["value"]))
    for r in universe:
        got = s.run([rows(r)],"inverse-r")
        check(as_set(got["value"]) == reference.inverse(r), "Exhaustive finite inverse mismatch")
    seed = frozenset({("a","b")})
    inventories = {}
    for name, mechanisms in (("both", {"join","inverse"}),("join-only", {"join"}),
                             ("inverse-only", {"inverse"}),("neither",set())):
        actual = {seed}
        while True:
            newer = set(actual)
            if "join" in mechanisms:
                newer.update(as_set(s.run([rows(a),rows(b)], "join-r")["value"]) for a,b in product(actual,repeat=2))
            if "inverse" in mechanisms:
                newer.update(as_set(s.run([rows(r)],"inverse-r")["value"]) for r in actual)
            if newer == actual:
                break
            actual = newer
        check(actual == reference.closure(seed,mechanisms), f"Closure mismatch {name}")
        inventories[name] = sorted(sorted(list(e) for e in relation) for relation in actual)
    counts = {k:len(v) for k,v in inventories.items()}
    check(counts == {"both":5,"join-only":2,"inverse-only":2,"neither":1}, "Unexpected ablation")
    abbreviations = []
    for form, original, alternative in [
        ("点","(点 (raw R))","(quote (raw R))"),
        ("接","(接 (cons (edge a b) nil) (cons (edge b c) nil))",
             "(! join-r (cons (edge a b) nil) (cons (edge b c) nil))"),
    ]:
        expected = s.evaluate(original)
        role = s.forms.pop(form)
        try:
            without = s.evaluate(original)
            replaced = s.evaluate(alternative)
        finally:
            s.forms[form] = role
        check(without["value"] != expected["value"] and replaced["value"] == expected["value"], "Surface ablation failed")
        abbreviations.append({"form":form,"originalBytes":len(original.encode()),"alternativeBytes":len(alternative.encode()),
                              "originalFuel":expected["primitiveFuel"],"alternativeFuel":replaced["primitiveFuel"]})
    role = s.forms.pop("圆")
    try:
        refuses(lambda: circle(s,"(圆 toggle on)",3),"SI_CIRCLE")
        replacement = s.run([reference.nat(3),"on"],"collect-toggle")
    finally:
        s.forms["圆"] = role
    circle_trace = circle(s,"(圆 toggle on)",3)
    check(replacement["value"] == linked(circle_trace["trace"]), "Recursive circle alternative differs")
    abbreviations.append({"form":"圆","originalFuel":circle_trace["primitiveFuel"],
                          "alternativeFuel":replacement["primitiveFuel"],"observation":"first three transitions"})
    usual = "(module t (典 t () item))"
    neutral = "(module t (clause t () item))"
    ordinary = s.build(usual)
    role = s.forms.pop("典")
    try:
        refuses(lambda: s.build(usual),"SI_MODULE")
        replacement = s.build(neutral)
    finally:
        s.forms["典"] = role
    check(ordinary["artifact"] == replacement["artifact"], "Neutral law alternative differs")
    abbreviations.append({"form":"典","originalBytes":len(usual.encode()),"alternativeBytes":len(neutral.encode()),
                          "primitiveArtifactEqual":True})
    return {"status": "PASS_RELATIVE_MINIMALITY", "joinPairs": 256, "inverseTables":16,
            "surfaceAblations":abbreviations,
            "totalJoinPrimitiveFuel":fuel, "totalJoinValueBytes":byte_cost, "closure":inventories,
            "sizes":counts, "universalMinimality":"OPEN",
            "constructorAudit":{"point":"host term quotation witness","circle":"bounded demand of equations",
                                "law":"quoted executable clauses","connect":"finite join",
                                "primitiveNecessity":"proven only for two-operation removal under the frozen witness carrier"}}


def E8(s, holdout):
    text_ = text(EXAMPLES / "assembler.si")
    source_module = parse(text_)
    prior = s.build(text_)
    recipe = ["recipe", source_module[1], linked([
        ["unit", name, ["params", *formal], plain(body)]
        for _,name,formal,body in source_module[2:]
    ])]
    first = s.backend.run(prior["artifact"], "assemble", [recipe])
    child = compile_generated(s.backend, first["value"], {"prior": prior["imageRoot"]})
    second = s.backend.run(child["artifact"], "assemble", [recipe])
    regenerated = compile_generated(s.backend, second["value"])
    check(first["value"] == second["value"] and prior["source"] == child["source"] == regenerated["source"]
          and prior["artifact"] == child["artifact"] == regenerated["artifact"], "Partial compiler replay differs")
    name, sample = holdout["assembler"]
    independent_source = '(module ' + name + ' (clause ' + name + ' ($x) (held $x $x)))'
    expected = ["held", sample, sample]
    witness_recipe = ["recipe", name, linked([["unit", name, ["params","$x"], ["held","$x","$x"]]])]
    witness = s.backend.run(child["artifact"], "assemble", [witness_recipe])
    witness_child = compile_generated(s.backend, witness["value"], {"assembler":child["imageRoot"]})
    witness_run = s.backend.run(witness_child["artifact"], name, [sample])
    check(witness_child["artifact"] == s.build(independent_source)["artifact"]
          and witness_run["value"] == expected, "Rebuilt assembler failed the held-out program")
    write_json(OUT / "self-rebuilt-assembler.json", child)
    return {"status":"PASS_PARTIAL_BOOTSTRAP", "generatedSourceEqual":True, "primitiveArtifactEqual":True,
            "original":prior["imageRoot"],"recreated":child["imageRoot"],"newExecution":second,
            "heldout":{"expected":expected,"executed":witness_run,"directArtifactEqual":True},
            "fullSelfHosting":"OPEN"}


def main():
    holdout_path = EXAMPLES / "heldout.json"
    holdout_pin = sha(holdout_path)
    backend = Backend()
    session = Session(backend)
    runs = {"E1":E1(session), "E2":E2(session,read_json(holdout_path))}
    runs["E3"] = E3(session,read_json(holdout_path))
    runs["E4"] = E4(session)
    runs["E5"] = E5(session)
    runs["E6"] = E6(session,read_json(holdout_path))
    runs["E7"] = E7(session)
    runs["E8"] = E8(session,read_json(holdout_path))
    check(sha(holdout_path) == holdout_pin, "Holdout changed during replay")
    check("rl.e12_verify" not in sys.modules and "rl.e11_ast" not in sys.modules,
          "The E13 route loaded an older validation or compilation path")
    equation_cycle = run_equation_cycle(session)
    four_equations = run_four_equations(session)
    wave_inversion = run_wave_inversion(session)
    evidence = {"format":"si.acceptance.v0.1-candidate","status":"PASS_BOUNDED",
                "parentManifests":backend.pins,"heldoutSha256":holdout_pin,
                "siInputsSha256":{path.relative_to(HERE).as_posix():sha(path)
                                  for path in sorted([*HERE.glob("*.py"),*(HERE/"si").glob("*.py"),
                                                      *EXAMPLES.iterdir()]) if path.is_file()},
                "backend":{"verifierRoot":backend.verifier.root, "verifiedFunctions":backend.verifier.functions,
                           "verifiedInstructions":backend.verifier.instructions,
                           "legacyBytecodeVerifierImported":False,"legacyASTCompilerImported":False,
                           "shapeLane":"RL E3 Python rewrite library"},
                "experiments":runs,
                "equationCycle":{"status":equation_cycle["status"],
                                 "reportSha256":sha(OUT/"equation-cycle.json"),
                                 "imageSha256":sha(OUT/"equation-machine.json")},
                "fourEquations":{"status":four_equations["status"],
                                 "reportSha256":sha(OUT/"four-equations.json"),
                                 "imageSha256":sha(OUT/"wave-stencil.json")},
                "waveInversion":{"status":wave_inversion["status"],
                                 "artifactSha256":{"wave-inversion.json":sha(OUT/"wave-inversion.json"),
                                                   **{case["generation"]["image"]:case["generation"]["sha256"]
                                                      for case in wave_inversion["cases"]}}}}
    write_json(OUT / "acceptance.json", evidence)
    print(json.dumps({name: outcome["status"] for name,outcome in runs.items()}))


if __name__ == "__main__":
    main()

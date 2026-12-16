"""SI policy evolution driven by native RCL decisions, with an RL E13 mirror."""
import json
import os
import re
import subprocess
from collections import defaultdict
from itertools import combinations_with_replacement
from pathlib import Path

from evolve15 import execute, stats, wire_path, tuple_path, check, partition, verify_chain, RULE
from four_equations import nat, items, matrix_value
from si.bridge import HERE, read_json, write_json, sha, root
from si.core import Session, generated_rows, envelope, read_module, parse
from rl.e4_source import linked, check_source
from wave_inversion import build_inverter, catalog, CASE_FILE, inventory, clauses, ANCESTOR

OUT = HERE / "evidence/fusion"
RCL = Path(os.environ.get("SI_RCL_DIR", HERE.parent/"RCL-development-20261118"))
COMPILER = RCL/"native/rclc.exe"
BOOT = RCL/"selfhost/compiler.rbc"
VM = RCL/"native/rclvm.exe"
READING = re.compile(r"r[0-3]")
PROBE = re.compile(r"pulse-[a-d]-read-[a-d]")


def link(session, program, parent):
    declarations = items(program[2])
    rules = declarations[1:]
    check(declarations[0] == ["decl","genome",["params"],linked(rules)],"Inconsistent emitted genome")
    body = "nil"
    helpers = []
    dispatch = []
    for start in reversed(range(0,len(rules),10)):
        chunk = rules[start:start+10]
        helper = f"block-{start}"
        helpers.append(["decl",helper,["params"],linked(chunk)])
        body = ["!","append",["!",helper],body]
        name = "ask" if start == 0 else f"ask-{start}"
        dispatch.extend([["decl",name,row[2],row[3]] for row in chunk])
        fallback = ["!",f"ask-{start+10}","$path"] if start+10 < len(rules) else "stop"
        dispatch.append(["decl",name,["params","$path"],fallback])
    definitions = clauses(ANCESTOR,{"compare"}) + clauses(HERE/"examples/relations.si",{"append"})
    definitions.extend(parse(RULE.read_text(encoding="utf-8"))[2:])
    _, fixed = read_module(["module","ask",*definitions],session.forms,{})
    rows = generated_rows(linked([["decl","genome",["params"],body],*helpers,*dispatch]))
    source = ["rl4-source","ask",linked([*fixed,*rows])]
    check_source(source)
    image = envelope(source,session.backend.compile(source),parent=parent,origin={"generator":sha(RULE)})
    check(execute(session,image,"genome",[])["value"] == linked(rules),"Chunking changed the genome")
    return image


def extract(session, image):
    rules = execute(session,image,"genome",[])["value"]
    policy = {}
    for declaration in items(rules):
        tag, name, formal, probe = declaration
        path = tuple_path(formal[1])
        check(tag == "decl" and name == "ask" and formal == ["params",wire_path(path)]
              and path not in policy and PROBE.fullmatch(probe)
              and all(READING.fullmatch(token) for token in path), "Invalid decision rule")
        policy[path] = probe
    check(all(not path or path[:-1] in policy for path in policy), "Unreachable decision")
    return policy


def encode(path):
    return "start" + "".join(path)


def rcl_source(policy, paths):
    expr = '"stop"'
    for path,probe in reversed(sorted(policy.items())):
        expr = f'choose((h == "{encode(path)}"), "{probe}", {expr})'
    lines = ["reality SIProbe {", f"  reckon ask(h : Text) -> Text = {expr}"]
    for i,path in enumerate(paths):
        lines.append(f'  facet probe.p{i} : Text = ask("{encode(path)}")')
    return "\n".join([*lines, "}", ""])


def native(session, image, generation):
    policy = extract(session,image)
    paths = sorted({(), *(p+(f"r{i}",) for p in policy for i in range(4))})
    prefix = OUT/f"g{generation:02}"
    source = prefix.with_suffix(".rcl")
    code = prefix.with_suffix(".rbc")
    source.write_text(rcl_source(policy,paths),encoding="utf-8",newline="\n")
    compiled = subprocess.run([COMPILER,BOOT,source,code],capture_output=True,timeout=60)
    if compiled.returncode:
        raise RuntimeError((compiled.stdout+compiled.stderr).decode(errors="replace")[:800])
    run = subprocess.run([VM,code],capture_output=True,timeout=30)
    if run.returncode:
        raise RuntimeError((run.stdout+run.stderr).decode(errors="replace")[:800])
    result = json.loads(run.stdout)
    check(result["status"] == "ok" and len(result["state"]) == len(paths),"Bad RCL result")
    table = {}
    for i,path in enumerate(paths):
        output = result["state"][f"probe.p{i}"]
        mirror = execute(session,image,"ask",[wire_path(path)])["value"]
        check(output == mirror == policy.get(path,"stop"), "Native and RL decisions differ")
        table[path] = output
    recovered = {p:name for p,name in table.items() if name != "stop"}
    check(recovered == policy, "Native inverse failed")
    ir = {"format":"si.finite-probe.v1-candidate","default":"stop",
          "rules":[[list(p),name] for p,name in sorted(recovered.items())]}
    write_json(prefix.with_suffix(".json"),{"ir":ir,"inputs":[list(p) for p in paths],"native":result})
    return table, {"generation":generation,"image":image["imageRoot"],"ir":root("fusion-ir",ir),
                   "source":sha(source),"rbc":sha(code),"receipt":sha(prefix.with_suffix(".json")),
                   "checkedPaths":len(paths)}


def feedback(table, responses):
    groups = defaultdict(list)
    for i,response in enumerate(responses):
        history = ()
        while table[history] != "stop":
            history += (response[table[history]],)
        groups[history].append(i)
    return dict(groups)


def verify(report):
    history = report["generations"]
    check(history[0]["generation"] == 15 and history[-1]["unique"] == 54, "Incomplete lineage")
    for i,row in enumerate(history):
        prefix = OUT/f"g{15+i:02}"
        for field, extension in (("source",".rcl"),("rbc",".rbc"),("receipt",".json")):
            check(sha(prefix.with_suffix(extension)) == row[field],"Changed fusion artifact")
        if i:
            check(history[i-1]["feedback"]["child"] == row["image"],"Broken chain")
    session = Session()
    final = session.adopt(read_json(OUT/"final-image.json"))
    check(final["imageRoot"] == history[-1]["image"] and sha(OUT/"final-image.json") == report["finalImage"],
          "Final image mismatch")
    check(sha(OUT/"identifications.json") == report["identifications"],"Changed identifications")
    receipt = read_json(prefix.with_suffix(".json"))
    state = receipt["native"]["state"]
    rules = linked([["decl","ask",["params",wire_path(path)],state[f"probe.p{i}"]]
                    for i,path in enumerate(receipt["inputs"]) if state[f"probe.p{i}"] != "stop"])
    program = execute(session,final,"emit",[rules])["value"]
    rebuilt = session.adopt(link(session,program,None))
    check(extract(session,rebuilt) == extract(session,final),"RCL to RL recovery failed")
    for i,path in enumerate(receipt["inputs"]):
        check(session.run([wire_path(path)],"ask")["value"] == state[f"probe.p{i}"],"Reverse replay failed")
    return rebuilt


def run():
    OUT.mkdir(exist_ok=True)
    baseline = verify_chain()
    session = Session()
    build_inverter(session)
    labels = read_json(CASE_FILE)["vertices"]
    models, reference, _ = catalog(session,labels)
    keys = sorted(models)
    probes = {f"pulse-{labels[j]}-read-{labels[i]}":(i,j)
              for i,j in combinations_with_replacement(range(len(labels)),2)}
    responses, oracle = [], []
    for key in keys:
        m = matrix_value(models[key][5])
        responses.append({n:f"r{m[i][j]}" for n,(i,j) in probes.items()})
        oracle.append({n:f"r{2*reference[key][i][j]}" for n,(i,j) in probes.items()})
    check(oracle == responses, "Model responses differ")
    history = []
    image = session.adopt(read_json(HERE/"evidence/evolution15/g15.json"))
    for generation in range(15, 55):
        table, receipt = native(session,image,generation)
        groups = feedback(table,responses)
        mirror, calls = partition(session,image,oracle,extract(session,image))
        check(groups == mirror, "Native feedback groups differ")
        metric = stats(groups)
        if history:
            check(metric["unresolvedPairs"] < history[-1]["unresolvedPairs"], "No progress")
            check(all(any(set(v).issubset(old) for old in previous) for v in groups.values()),
                  "A previously separated pair merged")
        previous = list(groups.values())
        history.append({**receipt,**metric,"queries":calls,"depth":max(map(len,groups))})
        if metric["worst"] == 1:
            break
        leaves = linked([["leaf",nat(len(group)),wire_path(path)] for path,group in sorted(groups.items())])
        focus = execute(session,image,"biggest",[leaves])["value"]
        branch = tuple_path(focus[2])
        subset = groups[branch]
        features = linked([["probe",name,linked([responses[k][name] for k in subset])] for name in probes])
        child = execute(session,image,"propose",[focus,features])["value"]
        check(child != "stalled","No informative refinement")
        image = session.adopt(link(session,child,image["imageRoot"]))
        history[-1]["feedback"] = {"path":list(branch),"indices":subset,"child":image["imageRoot"]}
    check(history[-1]["unique"] == len(keys), "Unresolved catalog")
    write_json(OUT/"final-image.json",image)
    write_json(OUT/"identifications.json",[
        {"answers":list(p),"model":inventory(keys[group[0]])} for p,group in sorted(groups.items())])
    report = {"status":"PASS_BOUNDED","baseline":baseline,"generations":history,
              "tools":{p.name:sha(p) for p in (COMPILER,BOOT,VM)},"source":sha(Path(__file__)),
              "finalImage":sha(OUT/"final-image.json"),"identifications":sha(OUT/"identifications.json")}
    rebuilt = verify(report)
    write_json(OUT/"from-native.json",rebuilt)
    report["recoveredImage"] = rebuilt["imageRoot"]
    write_json(OUT/"report.json",report)
    print(json.dumps(history[-1]))


if __name__ == "__main__":
    run()

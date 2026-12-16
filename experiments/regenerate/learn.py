"""Produce a real Session.extend child of the archived A3 image."""
import json
import subprocess

from ai_review import BOOT, COMPILER, VM, check
from experiments.shift.split import OUT as A3, PROBES
from si.bridge import HERE, read_json, sha, write_json
from rl.e4_source import linked
from .seal import OUT

SOURCE = HERE/"examples/regenerate.si"
PIN = "01b9d0372a0636faceb5ba1c95eb801f8a77d4ab35b19eb1d08ad05fc50c2518"


def residuals(probes, n, seen):
    rows = []
    for v in range(n):
        measured = [j for j in seen if j>=n and v in probes[j]]
        rows.append((4-int(seen[v][1])-sum(seen[j]=="r1" for j in measured), n-1-len(measured)))
    return rows


def kind(rows, pair):
    def tag(r,s):
        return "empty" if r==0 else "full" if r==s else "open"
    return "-".join(sorted(tag(*rows[i]) for i in pair))


def training():
    report = read_json(A3/"report.json")
    for f in ("samples.json","traces.json","image.json"):
        check(sha(A3/f)==report["hashes"][(A3/f).relative_to(HERE).as_posix()], "Changed A3 evidence")
    samples = read_json(A3/"samples.json")
    records = []
    for i,mode,b,status,_,events,_ in read_json(A3/"traces.json"):
        group,_,_,_,p = samples[i]
        if (mode,b,status,group)==("degree",15,"identified","corruption"):
            check(p not in dict(events), "Expected an unobserved A3 fault")
            records.append([i,kind(residuals(PROBES,5,dict(events)),PROBES[p])])
    check(len(records)==324, "Incomplete A3 failures")
    return records


def generate(session, records, keys):
    generator = session.adopt(session.build(SOURCE.read_text(encoding="utf-8")))
    scores = []
    for key in keys:
        n = "z"
        for start in range(0,len(records),24):
            batch = linked([item[1] for item in records[start:start+24]])
            n = session.run([key,batch,n],"tally")["value"]
        scores.append(["score",key,n])
    parent = session.adopt(read_json(A3/"image.json"))
    child = session.extend(generator,"regenerate",[linked(scores)])
    check(child["parent"]==parent["imageRoot"],"Parent mismatch")
    return child


def project(session, keys):
    decisions = {k:session.run([k],"revisit")["value"] for k in keys}
    expr = '"skip"'
    for k,action in decisions.items():
        if action=="measure":
            expr = f'choose((key == "{k}"), "measure", {expr})'
    lines = ["reality Regeneration {",f"  reckon revisit(key : Text) -> Text = {expr}"]
    lines += [f'  facet row.p{i} : Text = revisit("{k}")' for i,k in enumerate(keys)]
    src,code = OUT/"child.rcl", OUT/"child.rbc"
    src.write_text("\n".join(lines+["}", ""]), encoding="utf-8",newline="\n")
    subprocess.run([COMPILER,BOOT,src,code],check=True,capture_output=True,timeout=60)
    states = json.loads(subprocess.check_output([VM,code],timeout=30))["state"]
    check(states=={f"row.p{i}": decisions[k] for i,k in enumerate(keys)}, "Projection mismatch")
    write_json(OUT/"native.json",states)
    return decisions

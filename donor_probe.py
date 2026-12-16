"""Reproduce the optional read-only PMC and RGM source adapters."""
from argparse import ArgumentParser
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

from si.bridge import HERE, require, sha, write_json
from si.core import Session
from rl.e4_source import linked


def load_module(path, alias):
    spec = importlib.util.spec_from_file_location(alias, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[alias] = module
    spec.loader.exec_module(module)
    return module


def pmc_projection(path):
    compiler = load_module(path, "si_pmc_readonly")
    donor = 'def transition(signal):\n    if signal == "ready":\n        return "closed"\n    return "open"\n'
    compiled = compiler.lower(compiler.function(compiler.parse(donor),"transition"), ["Text"])
    source = ["reality SIPMC {", *["  "+r for r in compiled["reckons"]],
              '  facet si.ready : Text = pmc_result0("ready")',
              '  facet si.idle : Text = pmc_result0("idle")',
              '  facet si.other : Text = pmc_result0("other")', "}"]
    output = "\n".join(source) + "\n"
    (HERE / "evidence/pmc-projection.rcl").write_text(output,encoding="utf-8",newline="\n")
    return {"status":"PASS_PMC_LOWERED","compilerSha256":sha(path),"donor":donor,"contract":compiled,
            "rclSourceSha256":sha(HERE / "evidence/pmc-projection.rcl")}


def rgm_projection(package):
    script = """
import json
from pmc.taox_rgm_world import neighbors
record = {"cells":[0,0,0],"edges":[[0,1,2],[1,2,3]]}
print(json.dumps(neighbors(record),sort_keys=True))
"""
    run = subprocess.run([sys.executable,"-B","-c",script],cwd=package,text=True,encoding="utf-8",
                         capture_output=True,timeout=30)
    if run.returncode != 0:
        detail = run.stderr.splitlines()
        return {"status":"BLOCKED_IMPORT","error":detail[-1] if detail else "No output"}
    rows = json.loads(run.stdout)
    source = [(f"site-{i}",f"site-{int(j)}") for i, adj in enumerate(rows) for j, value in adj.items() if value]
    wire = linked([["edge",a,b] for a,b in sorted(source)])
    session = Session()
    session.adopt(session.build((HERE/"examples/demo.si").read_text(encoding="utf-8")))
    joined = session.run([wire,wire],"join-r")
    two = set()
    pending = joined["value"]
    while pending != "nil":
        _, (_tag, a,b), pending = pending
        two.add((a,b))
    oracle = {(a,b) for a,x in source for y,b in source if x == y}
    require(two==oracle,"SI_RGM","Two-hop RGM topology projection differs")
    return {"status":"PASS_RGM_TOPOLOGY_TRANSFER","moduleSha256":sha(package/"pmc/taox_rgm_world.py"),
            "RGMAdjacency":rows,"SIExecution":joined,"referencePairs":[list(e) for e in sorted(oracle)],
            "scope":"Synthetic unweighted topology after native RGM neighbors projection"}


def main():
    cli = ArgumentParser()
    cli.add_argument("--pmc-compiler", type=Path, default=HERE.parent/"PMC-v0.1-20261207/receiver-only/pmc/compiler.py")
    cli.add_argument("--rgm-package", type=Path, default=HERE.parent/"gods-home-rgm-use-20261209/publish/runtime/taox")
    args = cli.parse_args()
    reports = {"PMC": pmc_projection(args.pmc_compiler) if args.pmc_compiler.is_file() else {"status":"MISSING"},
               "RGM": rgm_projection(args.rgm_package) if args.rgm_package.is_dir() else {"status":"MISSING"}}
    write_json(HERE/"evidence/donor-ports.json",reports)
    print(json.dumps({k:v["status"] for k,v in reports.items()}))


if __name__ == "__main__":
    main()

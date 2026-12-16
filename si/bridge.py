"""Use the pinned RL E13 implementation and its sealed artifacts."""
import hashlib
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]
RL = Path(os.environ.get("SI_RL_DIR", HERE / "runtime")).resolve()
sys.path.insert(0, str(RL))

from rl import e7_runtime, e8_runtime, generation, rewrite, order
from rl.e10_runtime import GeneratedPolicy
from rl.e12_runtime import BytecodeLoader
from rl.e13_runtime import Verifier
from rl.wire import Rejected, canonical, read_json, require, root, write_json

E13 = "caf63641e5d85e9cd136d1a76dbb235c62adc5df293ffe24077e6552d4502d44"
E3 = "d458adf61db4e46f69aa9271bc3e61e7ebd93e735255979730c226b1a2d08290"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def baseline():
    reports = {}
    for name, expected in (("e3", E3), ("e13", E13)):
        base = RL / "evidence" / name
        require((base / "acceptance.json").is_file() and sha(base / "acceptance.json") == expected,
                "SI_RL_BASELINE", f"Expected manifest {name}")
        data = read_json(base / "acceptance.json")
        require(data["status"] == "PASS", "SI_RL_BASELINE", "Upstream acceptance did not pass")
        for filename, digest in data["artifactSha256"].items():
            require(sha(base / filename) == digest, "SI_RL_BASELINE", f"Changed inherited {filename}")
        if name == "e13":
            for filename, digest in data["fixedInputsSha256"].items():
                if filename.startswith("rl/") or filename == "e4_reference.py":
                    require(sha(RL / filename) == digest, "SI_RL_BASELINE", f"Changed inherited {filename}")
        reports[name] = expected
    for ref in ("vm-rules.json",):
        p = RL / "evidence" / "e6" / ref
        require(sha(p) == "e0a992085ab23a5ebec83a9ac5ce993a5a67709220bef2de485fc90f37ae935f",
                "SI_RL_BASELINE", f"Changed inherited {ref}")
    return reports


class Backend:
    def __init__(self):
        self.pins = baseline()
        base = RL / "evidence" / "e13"
        self.verifier = Verifier(read_json(base / "verifier-bytecode.json"))
        self.native = BytecodeLoader(read_json(base / "generator-bytecode.json"),
                                     read_json(base / "loader-capsule.json"), verifier=self.verifier.verify)
        self.policy = GeneratedPolicy(read_json(base / "e9-on-e13.json"), loader=self.native.load)
        self.lowerer = read_json(base / "lowerer-on-e13.json")

    def compile(self, source):
        return e8_runtime.lower(self.lowerer, source, machine_factory=self.policy.machine)

    def run(self, image, entry, args, fuel=100_000):
        return e8_runtime.execute(image, entry, args, fuel, machine_factory=self.policy.machine)

    def run_stack(self, source, args):
        base = RL / "evidence" / "e13"
        meta = read_json(base / "meta-on-e13.json")
        compiler = read_json(base / "stage3-on-e13.json")
        rules = read_json(RL / "evidence" / "e6" / "vm-rules.json")
        result = e7_runtime.compile_guest(meta, rules, compiler, source, machine_factory=self.policy.machine)
        run = e7_runtime.execute(meta, rules, result["artifact"], args, machine_factory=self.policy.machine)
        return {"compile": result, "run": run}

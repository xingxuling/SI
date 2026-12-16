"""A21: retain A20 validation, materialize only the sealed E9 execution policy."""
from hashlib import sha256
import json
from threading import Lock
from time import perf_counter_ns as clock

from si import bridge
from si.bridge import RL, Verifier, GeneratedPolicy, require, e8_runtime
from rl.e12_code import entries
from rl.wire import MAX_JSON_BYTES
from experiments.artifact import bundle


def pinned(name, digest):
    with (RL / "evidence/e13" / name).open("rb") as stream:
        raw = stream.read(MAX_JSON_BYTES + 1)
    require(len(raw) <= MAX_JSON_BYTES and sha256(raw).hexdigest() == digest,
            "SI_RL_BASELINE", "Changed inherited " + name)
    return json.loads(raw)


def execution_policy():
    # Recheck the exact bytes consumed, even if files changed after baseline().
    manifest = pinned("acceptance.json", bridge.E13)["artifactSha256"]
    def read(name):
        return pinned(name, manifest[name])
    verifier = Verifier(read("verifier-bytecode.json"))
    code = read("e9-bytecode.json")
    carrier = read("e9-on-e13.json")
    return GeneratedPolicy(carrier, loader=lambda _: entries(code, verifier=verifier.verify))


class LazyBackend:
    def __init__(self):
        self.pins = bridge.baseline()
        self.policy = None
        self.init_ns = 0
        self.lock = Lock()

    def run(self, image, entry, args, fuel=100_000):
        if self.policy is None:
            with self.lock:
                if self.policy is None:
                    tick = clock()
                    ready = execution_policy()
                    self.init_ns = clock() - tick
                    self.policy = ready
        return e8_runtime.execute(image, entry, args, fuel, machine_factory=self.policy.machine)


def load(path, trusted):
    tick = clock()
    try:
        data = bundle.decode(path, trusted)
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        reason = ("missing" if isinstance(error, FileNotFoundError) else
                  str(error) if isinstance(error, bundle.Invalid) else "malformed")
    else:
        checked = clock()
        backend = LazyBackend()
        if backend.pins == data["pins"]:
            rank = data["rank"]
            for k in bundle.MAPS:
                rank[k] = {tuple(p): v for p, v in rank[k]}
            env = (bundle.Executor(backend, data["planner"]), bundle.Executor(backend, data["evaluator"]),
                   data["table"], rank)
            return env, data["policy"], dict(route="lazy", verify=checked-tick, load=clock()-checked)
        reason = "pins"
    verified = clock()
    env, policy, times = bundle.setup()
    return env, policy, dict(route="fallback", reason=reason, verify=verified-tick, **times)

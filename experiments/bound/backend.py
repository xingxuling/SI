"""A22: bind a verified program once. Only the immutable carrier is shared."""
from time import perf_counter_ns as clock
from types import MappingProxyType

from experiments.lazy import backend as lazy
from rl.e8_runtime import (MAX_ARITY, MAX_FUEL, Program, Rejected, ValueGuard,
                           check_data, freeze, require, thaw)
from rl.e9_machine import Machine, natural


class Invocation(Machine):
    """Keep E9 call/finish intact, with a private budget and fresh registers."""
    def __init__(self, template, fuel):
        self.start, self.step = template.start, template.step
        self.table, self.entries = template.table, template.entries
        self.limit = natural(fuel, MAX_FUEL, "primitive fuel")
        self.used = 0


def bind(template, program_root, counts):
    # Preserve the E8 dynamic wire boundary on every call.
    def run(args, entry, fuel=100_000):
        counts[entry] += 1
        require(type(args) is list and len(args) <= MAX_ARITY,
                "INVALID_DATA", "Expected a bounded primitive argument list")
        for item in args:
            check_data(item)
        machine = Invocation(template, fuel)
        try:
            value = machine.call(entry, [freeze(item) for item in args])
        except Rejected as error:
            if error.code == "E7_META_NO_CLAUSE":
                raise Rejected("NO_MATCH", "No primitive function clause matches") from error
            raise
        ValueGuard()(value)
        return dict(status="EXECUTED", value=thaw(value), primitiveFuel=machine.used,
                    artifactRoot=program_root)
    return run


class Executor:
    def __init__(self, original):
        self.backend = original.backend
        self.counts = original.counts
        self.current = MappingProxyType({"imageRoot": original.current["imageRoot"]})
        self._image = original.current["artifact"]
        self.bind_ns = 0

    def run(self, args, entry, fuel=100_000):
        backend = self.backend
        with backend.lock:
            if self._image is not None:
                if backend.policy is None:
                    tick = clock()
                    backend.policy = lazy.execution_policy()
                    backend.init_ns = clock() - tick
                tick = clock()
                template = backend.policy.machine(Program.load(self._image), 0)
                template.entries = MappingProxyType(template.entries)
                direct = bind(template, self._image["programRoot"], self.counts)
                self.bind_ns = clock() - tick
                self.run = direct
                self._image = None
        return self.run(args, entry, fuel)


def load(path, trusted):
    env, policy, info = lazy.load(path, trusted)
    if info["route"] == "fallback":
        return env, policy, info
    tick = clock()
    planner, evaluator, table, rank = env
    env = (Executor(planner), Executor(evaluator), table, rank)
    return env, policy, dict(info, route="bound", wrap=clock()-tick)

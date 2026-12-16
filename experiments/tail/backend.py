"""Per-image LRU for the two pure SI entries. No decision or state caching."""
from collections import OrderedDict
from time import perf_counter_ns as clock
from experiments.bound import backend as bound
from rl.e8_runtime import check_data, freeze, thaw
from rl.e9_machine import MAX_FUEL


class Memo:
    def __init__(self, executor, entry, capacity=192):
        self.inner = executor
        self.entry = entry
        self.capacity = capacity
        self.cache = OrderedDict()
        self.backend = executor.backend
        self.current = executor.current
        self.counts = executor.counts
        self.hits = self.misses = 0

    @property
    def bind_ns(self):
        return self.inner.bind_ns

    def clear(self):
        self.cache.clear()
        self.hits = self.misses = 0

    def run(self, args, entry, fuel=100_000):
        if (type(entry) is not str or entry != self.entry or type(args) is not list
                or len(args) != 1 or type(fuel) is not int or not 0 <= fuel <= MAX_FUEL):
            return self.inner.run(args, entry, fuel)
        check_data(args[0])
        key = freeze(args[0])
        cached = self.cache.get(key)
        if cached is not None:
            value, used, root = cached
            if fuel < used:
                return self.inner.run(args, entry, fuel)
            self.cache.move_to_end(key)
            self.counts[entry] += 1
            self.hits += 1
            return dict(status="EXECUTED", value=thaw(value), primitiveFuel=used, artifactRoot=root)
        self.misses += 1
        result = self.inner.run(args, entry, fuel)
        self.cache[key] = freeze(result["value"]), result["primitiveFuel"], result["artifactRoot"]
        if len(self.cache) > self.capacity:
            self.cache.popitem(last=False)
        return result


def load(path, trusted):
    env, policy, info = bound.load(path, trusted)
    if info["route"] == "fallback":
        return env, policy, info
    tick = clock()
    env = (Memo(env[0],"floors"), Memo(env[1],"deep"), *env[2:])
    return env, policy, dict(info, route="memo", cache=clock()-tick)

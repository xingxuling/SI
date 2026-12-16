"""RT boundary: run the RL meta-program over E6 rules carried as plain terms."""

from collections import Counter, OrderedDict

from .e4_bytecode import Artifact
from .e4_source import MAX_ARITY, MAX_DATA_DEPTH, MAX_DATA_NODES, atom, check_data, check_source
from .e4_source import linked as wire_linked
from .e5_values import GUARD_CACHE, MAX_TRANSITIONS, decode, encode
from .e6_rules import Program, call_head
from .e7_primitives import MAX_FUEL, Program as PrimitiveProgram, legacy_machine
from .wire import natural, require, root

MAX_REWRITES = 2_000_000
HALT = ("term", "halt", "nil")


def linked(values):
    result = "nil"
    for value in reversed(values):
        result = ("cons", value, result)
    return result


def children(value):
    items = []
    while value != "nil":
        require(type(value) is tuple and len(value) == 3 and value[0] == "cons"
                and len(items) < MAX_ARITY, "INVALID_E7_VALUE", "Invalid encoded child list")
        items.append(value[1])
        value = value[2]
    return items


def term_encode(value):
    if type(value) is str:
        return ("atom", value)
    if type(value) is dict:
        return ("variable", value["var"])  # only checked E6 rule data uses this case
    return ("term", value[0], linked([term_encode(x) for x in value[1:]]))


def term_decode(value):
    if type(value) is tuple and len(value) == 2 and value[0] == "atom":
        return atom(value[1], "INVALID_E7_VALUE")
    require(type(value) is tuple and len(value) == 3 and value[0] == "term",
            "INVALID_E7_VALUE", "Expected an encoded term value")
    return [atom(value[1], "INVALID_E7_VALUE"), *(term_decode(x) for x in children(value[2]))]


class EncodedGuard:
    """Check the logical tree, independent of the extra cons cells of its encoding."""

    def __init__(self):
        self.recent = OrderedDict()

    def check(self, data, depth=0):
        require(depth <= MAX_DATA_DEPTH, "DATA_LIMIT", "Encoded term exceeds logical depth")
        if type(data) is tuple and len(data) == 2 and data[0] == "atom":
            atom(data[1], "INVALID_E7_VALUE")
            return 1, 0
        identity = id(data)
        cached = self.recent.get(identity)
        if cached is not None and cached[0] is data:
            self.recent.move_to_end(identity)
            size, height = cached[1:]
            require(depth + height <= MAX_DATA_DEPTH, "DATA_LIMIT", "Encoded term exceeds logical depth")
            return size, height
        require(type(data) is tuple and len(data) == 3 and data[0] == "term",
                "INVALID_E7_VALUE", "Expected an encoded term value")
        atom(data[1], "INVALID_E7_VALUE")
        size, height = 1, 0
        for child in children(data[2]):
            nodes, descendant = self.check(child, depth + 1)
            size += nodes
            height = max(height, descendant + 1)
            require(size <= MAX_DATA_NODES, "DATA_LIMIT", "Encoded term exceeds logical size")
        self.recent[identity] = (data, size, height)
        if len(self.recent) > GUARD_CACHE:
            self.recent.popitem(last=False)
        return size, height


class MetaReducer:
    def __init__(self, artifact, rules, rewrites, fuel, machine_factory=legacy_machine):
        self.machine = machine_factory(PrimitiveProgram.load(artifact), fuel)
        encoded = linked([("rule", r["id"], term_encode(r["lhs"]), term_encode(r["rhs"]))
                          for r in rules["rules"]])
        self.index = self.machine.call("index", [encoded])
        self.limit = natural(rewrites, MAX_REWRITES, "E7 root rewrite fuel")
        self.used = 0
        self.firings = Counter()

    def step(self, term):
        result = self.machine.call("step", [term, self.index])
        if result == "no-rule":
            return result
        require(type(result) is tuple, "INVALID_E7_STATE", "Malformed RL response")
        if len(result) == 2 and result[0] == "finished":
            return result
        require(len(result) == 3 and result[0] == "replaced" and type(result[1]) is str,
                "INVALID_E7_STATE", "Malformed RL rewrite response")
        require(self.used < self.limit, "E7_REWRITE_LIMIT", "Root rewrite budget exceeded")
        self.used += 1
        self.firings[result[1]] += 1
        return result

    def invoke(self, arguments):
        term = ("term", call_head("step"), linked([*arguments, HALT]))
        while True:
            result = self.step(term)
            require(result != "no-rule", "E7_NO_RULE", f"No RL rule matches root {term[1]}")
            if result[0] == "finished":
                return result[1]
            term = result[2]


def probe(artifact, rules, query, rewrites=MAX_REWRITES, fuel=MAX_FUEL):
    Program.load(rules)
    check_data(query)
    reducer = MetaReducer(artifact, rules, rewrites, fuel)
    result = reducer.step(term_encode(query))
    if result == "no-rule":
        return {"status": "NO_RULE"}
    value = result[-1]
    EncodedGuard().check(value)
    if result[0] == "finished":
        return {"status": "FINISHED", "value": term_decode(value)}
    return {"status": "REPLACED", "ruleId": result[1], "value": term_decode(value)}


def execute(artifact, rules, guest, arguments, transitions=MAX_TRANSITIONS,
            rewrites=MAX_REWRITES, fuel=MAX_FUEL, *, machine_factory=legacy_machine):
    transition_limit = natural(transitions, MAX_TRANSITIONS, "transitions")
    program = Program.load(rules)
    require(program.entry == "step", "INVALID_E7_VM", "Expected E6 step equations")
    guest_schema = Artifact.load(guest)
    require(type(arguments) is list and len(arguments) <= MAX_ARITY, "INVALID_DATA",
            "Expected a bounded list of guest arguments")
    require(len(arguments) == guest_schema.by_name[guest_schema.entry][0].arity,
            "ARITY_MISMATCH", "Guest arguments do not match its declared entry")
    for argument in arguments:
        check_data(argument)
    module = term_encode(guest)
    state = term_encode(["start", wire_linked([encode(value) for value in arguments])])
    guard = EncodedGuard()
    guard.check(state)
    reducer = MetaReducer(artifact, rules, rewrites, fuel, machine_factory)
    phases = Counter()
    for _ in range(transition_limit):
        phases[state[1]] += 1
        state = reducer.invoke([module, state])
        guard.check(state)
        require(len(state) == 3 and state[0] == "term", "INVALID_E7_STATE", "Malformed E5 state")
        head = state[1]
        if head in {"done", "trap"}:
            parts = children(state[2])
            require(len(parts) == 1, "INVALID_E7_STATE", "Malformed guest result")
            result = term_decode(parts[0])
            if head == "trap":
                require(type(result) is str, "INVALID_E7_STATE", "Malformed guest trap")
                require(False, result, "Guest raised an RL VM trap")
            value = decode(result)
            check_data(value)
            return {"status": "EXECUTED", "value": value, "transitions": sum(phases.values()),
                    "phaseCounts": dict(phases), "rootRewrites": reducer.used,
                    "ruleFirings": dict(reducer.firings), "primitiveFuel": reducer.machine.used,
                    "authority": "NONE"}
        require(head in {"select", "match", "exec"}, "INVALID_E7_STATE", "Unknown RL VM phase")
    require(False, "E7_TRANSITION_LIMIT", "Guest VM transition budget exceeded")


def compile_guest(meta, rules, compiler, source, transitions=MAX_TRANSITIONS,
                  rewrites=MAX_REWRITES, fuel=MAX_FUEL, *, machine_factory=legacy_machine):
    check_source(source)
    execution = execute(meta, rules, compiler, [source], transitions, rewrites, fuel,
                        machine_factory=machine_factory)
    artifact = execution["value"]
    Artifact.load(artifact)
    proof = {key: value for key, value in execution.items() if key not in {"status", "value"}}
    return {"format": "rl.e7-compile-receipt.v0.1-candidate", "status": "COMPILED",
            "metaRoot": meta["programRoot"], "rulesRoot": rules["programRoot"],
            "compilerRoot": root("e4-artifact", compiler), "sourceRoot": root("e4-source", source),
            "artifactRoot": root("e4-artifact", artifact), "engine": "e6-on-rl-meta-reducer",
            "artifact": artifact, **proof}


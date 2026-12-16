"""Run the E5 transition equations on E6 root rewrites, with E4 used only as a static gate."""

from collections import Counter

from .e4_bytecode import Artifact
from .e4_source import MAX_ARITY, check_data, check_source, linked
from .e5_values import MAX_TRANSITIONS, ValueGuard, decode, encode
from .e6_reducer import Program, Reducer
from .wire import natural, require, root

MAX_REWRITES = 2_000_000


def freeze(value):
    if isinstance(value, list):
        return (value[0], *(freeze(child) for child in value[1:]))
    return value


def execute(rules, guest, arguments, transitions=MAX_TRANSITIONS, fuel=MAX_REWRITES):
    transition_limit = natural(transitions, MAX_TRANSITIONS, "transitions")
    rewrite_limit = natural(fuel, MAX_REWRITES, "root rewrite fuel")
    program = Program.load(rules)
    require(program.entry == "step", "INVALID_E6_VM", "Expected E5 step equations")
    guest_schema = Artifact.load(guest)
    require(type(arguments) is list and len(arguments) <= MAX_ARITY, "INVALID_DATA",
            "Expected a bounded list of guest arguments")
    require(len(arguments) == guest_schema.by_name[guest_schema.entry][0].arity,
            "ARITY_MISMATCH", "Guest arguments do not match its declared entry")
    for argument in arguments:
        check_data(argument)

    module = freeze(guest)
    state = freeze(["start", linked([encode(value) for value in arguments])])
    guard = ValueGuard()
    guard(state)
    reducer = Reducer(program, rewrite_limit)
    phases = Counter()
    for _ in range(transition_limit):
        phases[state[0]] += 1
        state = reducer.invoke([module, state])
        guard(state)
        require(isinstance(state, tuple), "INVALID_E6_STATE", "RL step returned malformed state")
        if state[0] == "done":
            require(len(state) == 2, "INVALID_E6_STATE", "Malformed guest result")
            result = decode(state[1])
            check_data(result)
            return {"status": "EXECUTED", "value": result, "transitions": sum(phases.values()),
                    "phaseCounts": dict(phases), "rootRewrites": reducer.used, "authority": "NONE"}
        if state[0] == "trap":
            require(len(state) == 2 and type(state[1]) is str, "INVALID_E6_STATE", "Malformed guest trap")
            require(False, state[1], "Guest raised an RL VM trap")
        require(state[0] in {"select", "match", "exec"}, "INVALID_E6_STATE", "Unknown RL VM phase")
    require(False, "E6_TRANSITION_LIMIT", "Guest VM transition budget exceeded")


def compile_guest(rules, compiler, source, transitions=MAX_TRANSITIONS, fuel=MAX_REWRITES):
    check_source(source)
    execution = execute(rules, compiler, [source], transitions, fuel)
    artifact = execution["value"]
    Artifact.load(artifact)
    return {"format": "rl.e6-compile-receipt.v0.1-candidate", "status": "COMPILED",
            "rulesRoot": rules["programRoot"], "compilerRoot": root("e4-artifact", compiler),
            "sourceRoot": root("e4-source", source), "artifactRoot": root("e4-artifact", artifact),
            "engine": "e5-on-ordered-root-rewrite", "transitions": execution["transitions"],
            "phaseCounts": execution["phaseCounts"], "rootRewrites": execution["rootRewrites"],
            "artifact": artifact, "authority": "NONE"}


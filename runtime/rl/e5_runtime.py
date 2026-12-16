"""Drive an RL-defined guest VM using the existing E4 machine as a substrate."""

from collections import Counter

from .e4_machine import MAX_FUEL, Artifact, Machine
from .e4_source import MAX_ARITY, check_data, check_source, linked
from .e5_values import MAX_TRANSITIONS, ValueGuard, decode, encode
from .wire import natural, require, root

MAX_SUBSTRATE_FUEL = 12_000_000


def execute(vm, guest, arguments, transitions=MAX_TRANSITIONS, fuel=MAX_SUBSTRATE_FUEL):
    transition_limit = natural(transitions, MAX_TRANSITIONS, "transitions")
    fuel_limit = natural(fuel, MAX_SUBSTRATE_FUEL, "substrate fuel")
    machine_code = Artifact.load(vm)
    require(machine_code.entry == "step" and machine_code.by_name["step"][0].arity == 2,
            "INVALID_E5_VM", "The outer RL program must expose step(module, state)")
    guest_schema = Artifact.load(guest)
    require(type(arguments) is list and len(arguments) <= MAX_ARITY, "INVALID_DATA",
            "Expected a bounded list of guest arguments")
    require(len(arguments) == guest_schema.by_name[guest_schema.entry][0].arity,
            "ARITY_MISMATCH", "Guest arguments do not match its declared entry")
    for argument in arguments:
        check_data(argument)

    guard = ValueGuard()
    state = ["start", linked([encode(value) for value in arguments])]
    guard(state)
    used_fuel = 0
    phases = Counter()
    for _ in range(transition_limit):
        phases[state[0]] += 1
        require(used_fuel < fuel_limit, "E5_SUBSTRATE_LIMIT", "Outer RL instruction budget exceeded")
        machine = Machine(machine_code, min(MAX_FUEL, fuel_limit - used_fuel), value_check=guard)
        state = machine.invoke("step", [guest, state])
        used_fuel += machine.used
        require(type(state) is list and bool(state), "INVALID_E5_STATE", "RL step returned malformed state")
        if state[0] == "done":
            require(len(state) == 2, "INVALID_E5_STATE", "Malformed guest result")
            result = decode(state[1])
            check_data(result)
            return {"status": "EXECUTED", "value": result, "transitions": sum(phases.values()),
                    "phaseCounts": dict(phases), "substrateFuel": used_fuel, "authority": "NONE"}
        if state[0] == "trap":
            require(len(state) == 2 and type(state[1]) is str, "INVALID_E5_STATE", "Malformed guest trap")
            require(False, state[1], "Guest raised an RL VM trap")
        require(state[0] in {"select", "match", "exec"}, "INVALID_E5_STATE", "Unknown RL VM phase")
    require(False, "E5_TRANSITION_LIMIT", "Guest VM transition budget exceeded")


def compile_guest(vm, compiler, source, transitions=MAX_TRANSITIONS, fuel=MAX_SUBSTRATE_FUEL):
    check_source(source)
    execution = execute(vm, compiler, [source], transitions, fuel)
    artifact = execution["value"]
    Artifact.load(artifact)
    return {"format": "rl.e5-compile-receipt.v0.1-candidate", "status": "COMPILED",
            "vmRoot": root("e4-artifact", vm), "compilerRoot": root("e4-artifact", compiler),
            "sourceRoot": root("e4-source", source), "artifactRoot": root("e4-artifact", artifact),
            "engine": "rl-guest-vm-on-e4-substrate", "transitions": execution["transitions"],
            "phaseCounts": execution["phaseCounts"], "substrateFuel": execution["substrateFuel"],
            "artifact": artifact, "authority": "NONE"}

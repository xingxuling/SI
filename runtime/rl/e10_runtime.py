"""Build executable carrier artifacts with the RL emitter and load the E9 interface."""

from .carrier_abi import FOREIGN, FORMAT
from .e4_source import MAX_ARITY, check_data, linked
from .e5_values import ValueGuard
from .e7_primitives import MAX_FUEL, Program
from .e8_runtime import freeze, thaw
from .e9_machine import Machine, Policy, carry_instruction
from .wire import Rejected, require, root


def legacy_loader(artifact):
    from .e10_carrier import load

    return load(artifact)


def encode(primitive, mode):
    require(mode in {"plain", "carrier"}, "INVALID_E10_MODE", "Expected plain or carrier mode")
    program = Program.load(primitive)
    functions = []
    for i, fn in enumerate(program.functions):
        indexed = [("at", pc, carry_instruction(op)) for pc, op in enumerate(fn.code)]
        functions.append(("proc", fn.name, i, freeze(linked(list(range(fn.arity)))), fn.arity, freeze(linked(indexed))))
    foreign = [("foreign", name, arity) for name, (arity, _) in FOREIGN.items()] if mode == "carrier" else []
    return freeze(linked(functions)), freeze(linked(foreign))


class GeneratedPolicy:
    def __init__(self, artifact, *, loader=legacy_loader):
        entries = loader(artifact)
        require(artifact["mode"] == "carrier" and "start" in entries and "step" in entries,
                "INVALID_E10_CARRIER", "Expected the E9 machine interface")
        self.start, self.step = entries["start"], entries["step"]
        self.root = artifact["carrierRoot"]

    def machine(self, program, fuel):
        return Machine(self, program, fuel)


def seal(unit, primitive, emitter_root, mode, *, loader=legacy_loader):
    fields = {"format": FORMAT, "mode": mode, "inputRoot": primitive["programRoot"],
              "emitterRoot": emitter_root, "unit": thaw(unit)}
    carrier = {**fields, "carrierRoot": root("e10-carrier", fields)}
    loader(carrier)
    return carrier


def emit(emitter, primitive, mode, policy, legacy=False, *, loader=legacy_loader):
    machine_factory = Policy(policy).machine if legacy else GeneratedPolicy(policy, loader=loader).machine
    machine = machine_factory(Program.load(emitter), MAX_FUEL)
    try:
        unit = machine.call("emit", encode(primitive, mode))
    except Rejected as error:
        if error.code == "E7_META_NO_CLAUSE":
            raise Rejected("E10_UNSUPPORTED_CONTROL", "Expected E8 clause-local forward failure targets") from error
        raise
    return seal(unit, primitive, emitter["programRoot"], mode, loader=loader), machine.used


def emit_direct(emitter, primitive, mode, *, loader=legacy_loader):
    entries = loader(emitter)
    require(emitter["mode"] == "plain" and "emit" in entries, "INVALID_E10_CARRIER", "Expected the emitter entry")
    try:
        unit = entries["emit"](*encode(primitive, mode))
        return seal(unit, primitive, emitter["inputRoot"], mode, loader=loader)
    except RecursionError as error:
        raise Rejected("E10_CARRIER_LIMIT", "Generated emitter exhausted Python recursion") from error


def execute_plain(artifact, entry, arguments, *, loader=legacy_loader):
    entries = loader(artifact)
    require(artifact["mode"] == "plain" and entry in entries,
            "INVALID_E10_CARRIER", "Expected a named plain carrier function")
    require(type(arguments) is list and len(arguments) <= MAX_ARITY,
            "INVALID_DATA", "Expected a bounded argument list")
    for arg in arguments:
        check_data(arg)
    try:
        answer = entries[entry](*freeze(arguments))
    except Rejected as error:
        if error.code == "E9_POLICY_NO_CLAUSE":
            raise Rejected("NO_MATCH", "No emitted carrier clause matches") from error
        raise
    except RecursionError as error:
        raise Rejected("E10_CARRIER_LIMIT", "Emitted function exhausted Python recursion") from error
    except TypeError as error:
        raise Rejected("INVALID_E10_CALL", "Emitted function received the wrong argument count") from error
    ValueGuard()(answer)
    return {"status": "EXECUTED", "value": thaw(answer), "carrierRoot": artifact["carrierRoot"]}

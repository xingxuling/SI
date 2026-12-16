"""Wire boundary for the RL-defined E8 lowerer and ordinary primitive programs."""

from .e4_source import MAX_ARITY, check_data, check_source
from .e5_values import ValueGuard
from .e7_primitives import FORMAT, MAX_FUEL, MAX_FUNCTIONS, MAX_INSTRUCTIONS, Program, legacy_machine
from .wire import Rejected, require, root


def freeze(value):
    return tuple(freeze(item) for item in value) if type(value) is list else value


def thaw(value):
    return [thaw(item) for item in value] if type(value) is tuple else value


def tagged(value, name, arity):
    require(type(value) is tuple and len(value) == arity + 1 and value[0] == name,
            "INVALID_E8_OUTPUT", f"Expected {name} in lowerer output")
    return value[1:]


def sequence(value, limit):
    count = 0
    while value != "nil":
        require(count < limit, "INVALID_E8_OUTPUT", "Lowerer sequence exceeds its wire limit")
        item, value = tagged(value, "cons", 2)
        count += 1
        yield item


def number(value):
    result = 0
    while value != ("zero",):
        require(result < MAX_INSTRUCTIONS, "INVALID_E8_OUTPUT", "Lowerer integer exceeds its wire limit")
        value, = tagged(value, "s", 1)
        result += 1
    return result


def operand(value):
    if type(value) is str:
        return value
    if type(value) is tuple and value and value[0] == "operands":
        items, = tagged(value, "operands", 1)
        return [number(item) for item in sequence(items, MAX_ARITY)]
    return number(value)


def instruction(value):
    require(type(value) is tuple and 0 < len(value) <= 5 and type(value[0]) is str,
            "INVALID_E8_OUTPUT", "Malformed primitive instruction value")
    return [value[0], *(operand(item) for item in value[1:])]


def function(value):
    name, arity, slots, code = tagged(value, "fn", 4)
    return {"name": name, "arity": number(arity), "slots": number(slots),
            "code": [instruction(op) for op in sequence(code, MAX_INSTRUCTIONS)]}


def lower(lowerer, source, fuel=MAX_FUEL, *, machine_factory=legacy_machine):
    check_source(source)
    machine = machine_factory(Program.load(lowerer), fuel)
    value = machine.call("lower", [freeze(source)])
    rows, = tagged(value, "lowered", 1)
    body = {"format": FORMAT, "sourceRef": root("e4-source", source),
            "functions": [function(row) for row in sequence(rows, MAX_FUNCTIONS)]}
    artifact = {**body, "programRoot": root("e7-primitives", body)}
    Program.load(artifact)
    return {"format": "rl.e8-lower-receipt.v0.1-candidate", "status": "LOWERED",
            "lowererRoot": lowerer["programRoot"], "sourceRoot": body["sourceRef"],
            "artifactRoot": artifact["programRoot"], "primitiveFuel": machine.used,
            "artifact": artifact}


def execute(artifact, entry, arguments, fuel=MAX_FUEL, *, machine_factory=legacy_machine):
    require(type(arguments) is list and len(arguments) <= MAX_ARITY,
            "INVALID_DATA", "Expected a bounded primitive argument list")
    for value in arguments:
        check_data(value)
    machine = machine_factory(Program.load(artifact), fuel)
    try:
        value = machine.call(entry, [freeze(item) for item in arguments])
    except Rejected as error:
        if error.code == "E7_META_NO_CLAUSE":
            raise Rejected("NO_MATCH", "No primitive function clause matches") from error
        raise
    ValueGuard()(value)
    return {"status": "EXECUTED", "value": thaw(value), "primitiveFuel": machine.used,
            "artifactRoot": artifact["programRoot"]}

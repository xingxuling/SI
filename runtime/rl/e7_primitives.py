"""A register substrate for a fixed RL program. Guest rules are opaque data here."""

from dataclasses import dataclass

from .e4_source import MAX_ARITY, atom
from .wire import digest, identifier, keys, natural, require, root

FORMAT = "rl.e7-primitives.v0.1-candidate"
MAX_FUNCTIONS = 128
MAX_REGISTERS = 512
MAX_INSTRUCTIONS = 4096
MAX_STACK = 1024
MAX_FUEL = 100_000_000
ARITIES = {"shape": 4, "literal": 3, "same": 3, "field": 3, "const": 2,
           "node": 3, "call": 3, "tail": 2, "return": 1, "trap": 0}


@dataclass(frozen=True)
class Function:
    name: str
    arity: int
    slots: int
    code: tuple


def validate_code(fn, headers):
    """Verify primitive operands and initialized registers without interpreting any rules."""
    incoming = {0: set(range(fn.arity))}
    code = fn.code

    def flow(target, registers):
        require(target < len(code), "INVALID_PRIMITIVES", "Control falls through the function")
        if target in incoming:
            incoming[target].intersection_update(registers)
        else:
            incoming[target] = registers.copy()

    def reg(i):
        return natural(i, fn.slots - 1, "primitive register")

    for pc, instruction in enumerate(code):
        require(type(instruction) is list and bool(instruction), "INVALID_PRIMITIVES", "Malformed instruction")
        op, *operands = instruction
        require(type(op) is str and op in ARITIES and len(operands) == ARITIES[op],
                "INVALID_PRIMITIVES", "Unknown primitive or invalid operands")
        reads, wrote, jump = [], None, None
        if op == "shape":
            loc, label, arity, jump = operands
            reads = [reg(loc)]
            atom(label, "INVALID_PRIMITIVES")
            natural(arity, MAX_ARITY, "primitive shape arity")
        elif op == "literal":
            loc, literal, jump = operands
            reads = [reg(loc)]
            atom(literal, "INVALID_PRIMITIVES")
        elif op == "same":
            left, right, jump = operands
            reads = [reg(left), reg(right)]
        elif op == "field":
            dest, loc, index = operands
            wrote, reads = reg(dest), [reg(loc)]
            require(natural(index, MAX_ARITY, "primitive field") > 0,
                    "INVALID_PRIMITIVES", "The tag is not an operand field")
        elif op == "const":
            dest, literal = operands
            wrote = reg(dest)
            atom(literal, "INVALID_PRIMITIVES")
        elif op in {"node", "call", "tail"}:
            reference, slots = operands[-2:]
            require(type(slots) is list and len(slots) <= MAX_ARITY,
                    "INVALID_PRIMITIVES", "Invalid primitive arguments")
            reads = [reg(slot) for slot in slots]
            if op != "tail":
                wrote = reg(operands[0])
            if op == "node":
                atom(reference, "INVALID_PRIMITIVES")
            else:
                callee = natural(reference, len(headers) - 1, "primitive call target")
                require(len(slots) == headers[callee][1], "ARITY_MISMATCH", "Primitive call arity")
        elif op == "return":
            reads = [reg(operands[0])]
        if op in {"shape", "literal", "same"}:
            require(type(jump) is int and pc < jump < len(code), "INVALID_PRIMITIVES", "Non-forward guard")
        known = incoming.get(pc)
        if known is None:
            continue
        require(set(reads) <= known, "INVALID_PRIMITIVES", "Primitive reads an uninitialized register")
        if jump is not None:
            flow(jump, known)
        if op not in {"tail", "return", "trap"}:
            flow(pc + 1, known if wrote is None else known | {wrote})


@dataclass(frozen=True)
class Program:
    functions: tuple

    @classmethod
    def load(cls, value):
        keys(value, "format sourceRef functions programRoot", "INVALID_PRIMITIVES")
        raw = value["functions"]
        require(value["format"] == FORMAT and type(raw) is list and 0 < len(raw) <= MAX_FUNCTIONS,
                "INVALID_PRIMITIVES", "Invalid primitive program")
        digest(value["sourceRef"])
        body = {k: v for k, v in value.items() if k != "programRoot"}
        require(root("e7-primitives", body) == value["programRoot"], "INVALID_PRIMITIVES",
                "Primitive program digest mismatch")
        functions = []
        for row in raw:
            keys(row, "name arity slots code", "INVALID_PRIMITIVES")
            arity = natural(row["arity"], MAX_ARITY, "function arity")
            slots = natural(row["slots"], MAX_REGISTERS, "function registers")
            code = row["code"]
            require(slots >= arity and type(code) is list and 0 < len(code) <= MAX_INSTRUCTIONS,
                    "INVALID_PRIMITIVES", "Invalid function register or code size")
            functions.append(Function(identifier(row["name"]), arity, slots, tuple(code)))
        require(len({fn.name for fn in functions}) == len(functions), "INVALID_PRIMITIVES",
                "Duplicate primitive function")
        headers = [(fn.name, fn.arity) for fn in functions]
        for fn in functions:
            validate_code(fn, headers)
        return cls(tuple(functions))


def legacy_machine(program, fuel):
    from .e7_legacy_machine import Machine

    return Machine(program, fuel)


def __getattr__(name):
    if name == "Machine":
        from .e7_legacy_machine import Machine

        return Machine
    raise AttributeError(name)

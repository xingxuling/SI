"""Historical Python verifier for the E12 reference path."""

from dataclasses import dataclass

from .e4_source import MAX_ARITY
from .e12_code import ABI, BRANCH, FAULT, MAX_WORDS
from .wire import natural, require

WIDE = {"LOAD_CONST", "LOAD_FAST", "STORE_FAST", "LOAD_GLOBAL", BRANCH}
RETURN = "RETURN_VALUE"
VALUE = "value"
NULL = "null"


@dataclass(frozen=True)
class Operation:
    name: str
    arg: int
    next: int


def decode(code):
    require(type(code) is bytes and 0 < len(code) <= 2 * MAX_WORDS and len(code) % 2 == 0,
            FAULT, "Invalid bytecode size")
    codes = {value: (name, caches) for name, (value, caches) in ABI.items()}
    operations, cursor = {}, 0
    while cursor < len(code):
        start = cursor
        opcode, arg = code[cursor:cursor + 2]
        cursor += 2
        prefix = opcode == ABI["EXTENDED_ARG"][0]
        if prefix:
            require(cursor < len(code), FAULT, "Missing instruction after extended operand")
            opcode, low = code[cursor:cursor + 2]
            cursor += 2
            arg = (arg << 8) | low
        require(opcode in codes, FAULT, "Unknown opcode outside the E12 profile")
        name, caches = codes[opcode]
        require(name not in {"CACHE", "EXTENDED_ARG"} and (not prefix or name in WIDE and arg >= 256),
                FAULT, "Unexpected word encoding")
        finish = cursor + 2 * caches
        require(finish <= len(code) and code[cursor:finish] == bytes(2 * caches), FAULT, "Malformed inline cache")
        operations[start] = Operation(name, arg, finish)
        cursor = finish
    return operations


def operands(operations, entry, names, functions):
    require(operations[0] == Operation("RESUME", 0, 2), FAULT, "Expected entry RESUME")
    previous = None
    for pc, item in operations.items():
        name, arg, next_pc = item.name, item.arg, item.next
        if name == "RESUME":
            require(pc == 0, FAULT, "Unexpected RESUME")
        elif name in {"LOAD_FAST", "STORE_FAST"}:
            require(arg < entry["locals"], FAULT, "Invalid local reference")
        elif name == "LOAD_CONST":
            require(arg < len(entry["consts"]), FAULT, "Invalid constant reference")
        elif name == "LOAD_GLOBAL":
            require(arg % 2 == 1 and arg // 2 < len(names) and names[arg // 2] in functions,
                    FAULT, "Invalid named call reference")
        elif name == BRANCH:
            destination = next_pc + 2 * arg
            require(destination in operations and operations[destination].name != "CALL",
                    FAULT, "Invalid jump destination")
        elif name == "COMPARE_OP":
            require(arg == 2, FAULT, "Only equality is emitted by the E12 profile")
        elif name == "BUILD_TUPLE":
            natural(arg, MAX_ARITY + 1, "tuple operand")
        elif name in {"PRECALL", "CALL"}:
            natural(arg, MAX_ARITY + 1, "call operand")
            if name == "PRECALL":
                partner = operations.get(next_pc)
                require(partner is not None and partner.name == "CALL" and partner.arg == arg,
                        FAULT, "Missing matching CALL")
            else:
                require(previous is not None and previous.name == "PRECALL" and previous.arg == arg,
                        FAULT, "Missing matching PRECALL")
        else:
            require(arg == 0, FAULT, "Unexpected operand for an operandless opcode")
        require(name == RETURN or next_pc in operations, FAULT, "Instruction falls off its function")
        previous = item


def verify_flow(operations, entry, names, functions):
    incoming = {0: ((), frozenset(range(entry["arity"])))}

    def receive(destination, values, locals_):
        before = incoming.get(destination)
        if before is not None:
            require(before[0] == values, FAULT, "Inconsistent operand stacks at an instruction")
            locals_ = before[1] & locals_
        incoming[destination] = values, locals_

    for pc, item in operations.items():
        if pc not in incoming:
            continue
        stack, locals_ = incoming[pc]
        name, arg, next_pc = item.name, item.arg, item.next

        def take_values(count):
            require(len(stack) >= count and all(value == VALUE for value in stack[len(stack)-count:]),
                    FAULT, "Invalid operand stack for instruction")
            return stack[:len(stack)-count]

        if name == "LOAD_FAST":
            require(arg in locals_, FAULT, "Uninitialized local slot")
            stack += (VALUE,)
        elif name == "STORE_FAST":
            stack = take_values(1)
            locals_ |= {arg}
        elif name == "LOAD_CONST":
            stack += (VALUE,)
        elif name == "LOAD_GLOBAL":
            stack += (NULL, ("callable", functions[names[arg // 2]]))
        elif name in {"BINARY_SUBSCR", "COMPARE_OP"}:
            stack = take_values(2) + (VALUE,)
        elif name == "BUILD_TUPLE":
            stack = take_values(arg) + (VALUE,)
        elif name == BRANCH:
            stack = take_values(1)
            receive(next_pc + 2 * arg, stack, locals_)
        elif name == "RETURN_VALUE":
            require(stack == (VALUE,), FAULT, "Return stack must contain one value")
            continue
        elif name == "PRECALL":
            start = take_values(arg)
            require(start[-2:] == (NULL, ("callable", arg)), FAULT, "Invalid call stack or arity")
        elif name == "CALL":
            stack = stack[:len(stack) - arg - 2] + (VALUE,)
        require(len(stack) <= entry["stack"], FAULT, "RL stack bound is too small")
        receive(next_pc, stack, locals_)



def verify(code, row, names, signatures):
    operations = decode(code)
    operands(operations, row, names, signatures)
    verify_flow(operations, row, names, signatures)

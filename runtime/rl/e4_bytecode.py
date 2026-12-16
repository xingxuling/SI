"""Static validation and decoding of candidate E4 bytecode."""

from dataclasses import dataclass

from .e4_source import (BYTECODE, MAX_ARITY, MAX_CLAUSES, MAX_EXPR_DEPTH, MAX_OPS,
                        atom, check_data, form, list_items)
from .wire import identifier, require


def instruction(raw, known):
    require(type(raw) is list and len(raw) in (1, 2) and type(raw[0]) is str
            and raw[0] in known, "INVALID_BYTECODE", "Unknown instruction")
    op = raw[0]
    arity = known[op]
    require(len(raw) == arity + 1, "INVALID_BYTECODE", f"Wrong operand count for {op}")
    return op, raw[1] if arity else None


def decode_matcher(raw):
    arities = {"match-lit": 1, "bind": 1, "enter": 1, "leave": 0}
    depth_sizes = [0]
    names = set()
    instructions = []
    for item in list_items(raw, MAX_OPS, "INVALID_BYTECODE"):
        op, operand = instruction(item, arities)
        if op == "leave":
            require(len(depth_sizes) > 1, "INVALID_BYTECODE", "Matcher leaves the argument frame")
            depth_sizes.pop()
        else:
            depth_sizes[-1] += 1
            require(depth_sizes[-1] <= MAX_ARITY, "INVALID_BYTECODE", "Too many matcher slots")
            if op == "bind":
                names.add(identifier(operand))
            else:
                atom(operand, "INVALID_BYTECODE")
            if op == "enter":
                require(len(depth_sizes) < MAX_EXPR_DEPTH, "INVALID_BYTECODE", "Matcher nesting limit")
                depth_sizes.append(0)
        instructions.append((op, operand))
    require(len(depth_sizes) == 1, "INVALID_BYTECODE", "Unclosed matcher frame")
    return depth_sizes[0], names, tuple(instructions)


def decode_stack(raw, names):
    arities = {"push": 1, "load": 1, "mark": 0, "build": 1, "invoke": 1}
    depth_sizes = [0]
    calls = []
    instructions = []
    for item in list_items(raw, MAX_OPS, "INVALID_BYTECODE"):
        op, operand = instruction(item, arities)
        if op == "mark":
            require(len(depth_sizes) < MAX_EXPR_DEPTH, "INVALID_BYTECODE", "Stack nesting limit")
            depth_sizes.append(0)
        elif op in {"build", "invoke"}:
            require(len(depth_sizes) > 1, "INVALID_BYTECODE", "Instruction has no argument frame")
            argc = depth_sizes.pop()
            depth_sizes[-1] += 1
            if op == "invoke":
                calls.append((identifier(operand), argc))
            else:
                atom(operand, "INVALID_BYTECODE")
        else:
            depth_sizes[-1] += 1
            if op == "load":
                require(identifier(operand) in names, "UNBOUND_VARIABLE", "Bytecode load is not bound")
            else:
                atom(operand, "INVALID_BYTECODE")
        require(depth_sizes[-1] <= MAX_ARITY, "INVALID_BYTECODE", "Too many stack values")
        instructions.append((op, operand))
    require(depth_sizes == [1], "INVALID_BYTECODE", "A clause must return exactly one value")
    return tuple(instructions), calls


@dataclass(frozen=True)
class Clause:
    arity: int
    matcher: tuple
    instructions: tuple


@dataclass(frozen=True)
class Artifact:
    entry: str
    by_name: dict

    @classmethod
    def load(cls, value):
        check_data(value)
        entry, clauses = form(value, BYTECODE, 2, "INVALID_BYTECODE")
        identifier(entry)
        by_name, signatures, all_calls = {}, {}, []
        for raw in list_items(clauses, MAX_CLAUSES, "INVALID_BYTECODE"):
            name, patterns, code = form(raw, "function", 3, "INVALID_BYTECODE")
            identifier(name)
            arity, names, matcher = decode_matcher(patterns)
            instructions, calls = decode_stack(code, names)
            require(signatures.setdefault(name, arity) == arity, "ARITY_MISMATCH",
                    f"Inconsistent bytecode arity for {name}")
            all_calls.extend(calls)
            by_name.setdefault(name, []).append(Clause(arity, matcher, instructions))
        require(entry in signatures, "UNDEFINED_FUNCTION", "Bytecode has no entry definition")
        for name, argc in all_calls:
            require(name in signatures, "UNDEFINED_FUNCTION", f"Undefined bytecode function {name}")
            require(signatures[name] == argc, "ARITY_MISMATCH", f"Bytecode invocation mismatch for {name}")
        return cls(entry, {name: tuple(rules) for name, rules in by_name.items()})

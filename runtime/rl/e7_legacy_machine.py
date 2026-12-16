"""Historical E7 dynamic primitive interpreter. E9 can run without this module."""

from .e7_primitives import MAX_FUEL, MAX_STACK
from .wire import Rejected, natural, require


class Machine:
    """Conditional jumps, field access, construction, and calling convention only."""

    def __init__(self, program, fuel):
        self.program = program
        self.entries = {fn.name: i for i, fn in enumerate(program.functions)}
        self.limit = natural(fuel, MAX_FUEL, "primitive fuel")
        self.used = 0

    def call(self, name, arguments):
        functions = self.program.functions
        require(name in self.entries, "INVALID_PRIMITIVES", "Unknown primitive entry")
        fn = functions[self.entries[name]]
        require(len(arguments) == fn.arity, "ARITY_MISMATCH", "Primitive entry arity mismatch")
        frame = [*arguments, *([None] * (fn.slots - fn.arity))]
        code, pc, returns, spent = fn.code, 0, [], self.used
        while spent < self.limit:
            instruction = code[pc]
            op = instruction[0]
            pc += 1
            spent += 1
            if op == "shape":
                _, slot, label, arity, nope = instruction
                data = frame[slot]
                if type(data) is not tuple or len(data) != arity + 1 or data[0] != label:
                    pc = nope
            elif op == "literal":
                _, slot, literal, nope = instruction
                if frame[slot] != literal:
                    pc = nope
            elif op == "same":
                _, left, right, nope = instruction
                if frame[left] != frame[right]:
                    pc = nope
            elif op == "field":
                _, dest, slot, index = instruction
                data = frame[slot]
                if type(data) is not tuple or index >= len(data):
                    raise Rejected("INVALID_PRIMITIVE_FIELD", "Field selection outside tagged data")
                frame[dest] = data[index]
            elif op == "const":
                _, dest, literal = instruction
                frame[dest] = literal
            elif op == "node":
                _, dest, label, slots = instruction
                frame[dest] = (label, *(frame[slot] for slot in slots))
            elif op in {"call", "tail"}:
                target, slots = instruction[-2:]
                fn = functions[target]
                arguments = [frame[slot] for slot in slots]
                if op == "call":
                    require(len(returns) < MAX_STACK, "E7_PRIMITIVE_CALL_LIMIT", "Primitive call stack exceeded")
                    returns.append((code, pc, frame, instruction[1]))
                frame = arguments + [None] * (fn.slots - fn.arity)
                code, pc = fn.code, 0
            elif op == "return":
                value = frame[instruction[1]]
                if not returns:
                    self.used = spent
                    return value
                code, pc, frame, dest = returns.pop()
                frame[dest] = value
            else:
                raise Rejected("E7_META_NO_CLAUSE", "The RL meta-program has no applicable fixed equation")
        raise Rejected("E7_PRIMITIVE_LIMIT", "Primitive instruction budget exceeded")

"""Execute validated E7 programs using the RL-defined register policy."""

from .e4_source import linked
from .e7_primitives import MAX_FUEL, MAX_STACK
from .e8_runtime import freeze
from .wire import Rejected, natural, require

DIAGNOSTICS = {
    "E7_META_NO_CLAUSE": "The RL meta-program has no applicable fixed equation",
    "INVALID_PRIMITIVE_FIELD": "Field selection outside tagged data",
    "E7_PRIMITIVE_CALL_LIMIT": "Primitive call stack exceeded",
}


def carry_instruction(row):
    # List-valued wire operands are ordered register-index sequences.
    return tuple(freeze(linked(item)) if type(item) is list else item for item in row)


class Policy:
    def __init__(self, source):
        from .e9_policy import load

        self.start, self.step, self.root = load(source)

    def machine(self, program, fuel):
        return Machine(self, program, fuel)


class Machine:
    def __init__(self, policy, program, fuel):
        self.start, self.step = policy.start, policy.step
        self.table = tuple(("function", fn.slots, tuple(carry_instruction(row) for row in fn.code))
                           for fn in program.functions)
        self.entries = {fn.name: (i, fn.arity) for i, fn in enumerate(program.functions)}
        self.limit = natural(fuel, MAX_FUEL, "primitive fuel")
        self.used = 0

    def call(self, name, arguments):
        require(name in self.entries, "INVALID_PRIMITIVES", "Unknown primitive entry")
        index, arity = self.entries[name]
        require(len(arguments) == arity, "ARITY_MISMATCH", "Primitive entry arity mismatch")
        table, step = self.table, self.step
        try:
            state = self.start(table[index], arguments)
            for spent in range(self.used, self.limit):
                if state[0] != "next":
                    return self.finish(state, spent)
                _, code, pc, registers, continuation, depth = state
                state = step(code, pc, registers, continuation, depth, table, MAX_STACK)
            if state[0] != "next":
                return self.finish(state, self.limit)
        except RecursionError as error:
            raise Rejected("E9_POLICY_LIMIT", "RL carrier recursion exhausted") from error
        except (IndexError, TypeError, ValueError) as error:
            if isinstance(error, Rejected):
                raise
            raise Rejected("INVALID_E9_STATE", "Malformed RL carrier state") from error
        raise Rejected("E7_PRIMITIVE_LIMIT", "Primitive instruction budget exceeded")

    def finish(self, state, spent):
        require(type(state) is tuple and len(state) == 2, "INVALID_E9_STATE", "Malformed terminal state")
        status, value = state
        if status == "done":
            self.used = spent
            return value
        require(status == "refused" and value in DIAGNOSTICS, "INVALID_E9_STATE", "Unknown terminal state")
        raise Rejected(value, DIAGNOSTICS[value])

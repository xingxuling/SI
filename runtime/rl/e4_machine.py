"""Execute E4 stack artifacts. This module has no source lowering path."""

from .e4_bytecode import Artifact
from .e4_source import MAX_ARITY, check_data, check_source
from .wire import natural, require, root

MAX_FUEL = 400_000
DEFAULT_FUEL = 100_000
MAX_CALL_DEPTH = 128


class Machine:
    def __init__(self, code, fuel, *, value_check=check_data):
        self.code = code
        self.limit = natural(fuel, MAX_FUEL, "fuel")
        self.value_check = value_check
        self.used = 0
        self.calls = 0
        self.clause_attempts = 0

    def charge(self):
        require(self.used < self.limit, "FUEL_LIMIT", "Stack execution exceeded its instruction limit")
        self.used += 1

    def match(self, matcher, arguments):
        frames = [iter(arguments)]
        bindings = {}
        for op, operand in matcher:
            self.charge()
            if op == "leave":
                if next(frames.pop(), None) is not None:
                    return None
                continue
            value = next(frames[-1], None)
            if value is None:
                return None
            if op == "match-lit":
                if value != operand:
                    return None
            elif op == "bind":
                if bindings.setdefault(operand, value) != value:
                    return None
            else:
                if type(value) is not list or value[0] != operand:
                    return None
                frames.append(iter(value[1:]))
        return bindings if next(frames[0], None) is None else None

    def invoke(self, name, arguments, depth=0):
        require(depth < MAX_CALL_DEPTH, "CALL_LIMIT", "Stack execution exceeded its recursion limit")
        self.calls += 1
        clauses = self.code.by_name[name]
        require(len(arguments) == clauses[0].arity, "ARITY_MISMATCH", f"Invalid runtime arity for {name}")
        for clause in clauses:
            self.charge()
            self.clause_attempts += 1
            bindings = self.match(clause.matcher, arguments)
            if bindings is not None:
                return self.execute(clause.instructions, bindings, depth)
        require(False, "NO_MATCH", f"No matching clause for {name}")

    def execute(self, instructions, bindings, depth):
        frames = [[]]
        for op, operand in instructions:
            self.charge()
            if op == "push":
                frames[-1].append(operand)
            elif op == "load":
                frames[-1].append(bindings[operand])
            elif op == "mark":
                frames.append([])
            else:
                args = frames.pop()
                if op == "build":
                    value = [operand, *args]
                    self.value_check(value)
                else:
                    value = self.invoke(operand, args, depth + 1)
                frames[-1].append(value)
        return frames[0][0]


def execute_artifact(value, arguments, fuel=DEFAULT_FUEL):
    code = Artifact.load(value)
    require(type(arguments) is list and len(arguments) <= MAX_ARITY,
            "INVALID_DATA", "Expected a bounded list of call arguments")
    for argument in arguments:
        check_data(argument)
    machine = Machine(code, fuel)
    result = machine.invoke(code.entry, arguments)
    check_data(result)
    return {"status": "EXECUTED", "value": result, "spentFuel": machine.used, "calls": machine.calls,
            "clauseAttempts": machine.clause_attempts, "authority": "NONE"}


def compile_with(compiler, source, fuel=DEFAULT_FUEL):
    # In this path, the compiler is ordinary generated stack code and the
    # source tree is its input. Host validation supplies no lowering result.
    check_source(source)
    execution = execute_artifact(compiler, [source], fuel)
    artifact = execution["value"]
    Artifact.load(artifact)
    return {"format": "rl.e4-compile-receipt.v0.1-candidate", "status": "COMPILED",
            "compilerRoot": root("e4-artifact", compiler), "sourceRoot": root("e4-source", source),
            "artifactRoot": root("e4-artifact", artifact), "spentFuel": execution["spentFuel"],
            "calls": execution["calls"], "clauseAttempts": execution["clauseAttempts"],
            "artifact": artifact, "engine": "generated-stack-vm", "authority": "NONE"}

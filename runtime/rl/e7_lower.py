"""Bootstrap the fixed RL meta-program to primitive conditional and data instructions."""

from .e4_source import MAX_ARITY, check_source, list_items
from .e7_primitives import FORMAT, Program
from .wire import root


class FunctionLowering:
    def __init__(self, arity, targets):
        self.arity = arity
        self.targets = targets
        self.code = []
        self.maximum = arity

    def slot(self):
        slot = self.next_slot
        self.next_slot += 1
        self.maximum = max(self.maximum, self.next_slot)
        return slot

    def guard(self, *instruction):
        self.failures.append(len(self.code))
        self.code.append([*instruction, None])

    def pattern(self, raw, location):
        tag, name, *tail = raw
        if tag == "p-var":
            if name in self.bound:
                self.guard("same", self.bound[name], location)
            else:
                self.bound[name] = location
        elif tag == "p-lit":
            self.guard("literal", location, name)
        else:
            patterns = list_items(tail[0], MAX_ARITY)
            self.guard("shape", location, name, len(patterns))
            for i, pattern in enumerate(patterns, 1):
                field = self.slot()
                self.code.append(["field", field, location, i])
                self.pattern(pattern, field)

    def expression(self, raw):
        tag, name, *tail = raw
        if tag == "e-var":
            return self.bound[name]
        if tag == "e-lit":
            dest = self.slot()
            self.code.append(["const", dest, name])
            return dest
        args = [self.expression(e) for e in list_items(tail[0], MAX_ARITY)]
        dest = self.slot()
        if tag == "e-node":
            self.code.append(["node", dest, name, args])
        else:
            self.code.append(["call", dest, self.targets[name], args])
        return dest

    def clause(self, patterns, expression):
        self.next_slot, self.bound, self.failures = self.arity, {}, []
        for i, pattern in enumerate(patterns):
            self.pattern(pattern, i)
        if expression[0] == "e-call":
            _, name, args = expression
            slots = [self.expression(e) for e in list_items(args, MAX_ARITY)]
            self.code.append(["tail", self.targets[name], slots])
        else:
            slot = self.expression(expression)
            self.code.append(["return", slot])
        for location in self.failures:
            self.code[location][-1] = len(self.code)

    def finish(self, name):
        return {"name": name, "arity": self.arity, "slots": self.maximum, "code": [*self.code, ["trap"]]}


def lower(source):
    _, clauses = check_source(source)
    names = list(dict.fromkeys(name for name, _, _ in clauses))
    targets = {name: index for index, name in enumerate(names)}
    functions = {}
    for name, patterns, expression in clauses:
        if name not in functions:
            functions[name] = FunctionLowering(len(patterns), targets)
        functions[name].clause(patterns, expression)
    body = {"format": FORMAT, "sourceRef": root("e4-source", source),
            "functions": [functions[name].finish(name) for name in names]}
    artifact = {**body, "programRoot": root("e7-primitives", body)}
    Program.load(artifact)
    return artifact


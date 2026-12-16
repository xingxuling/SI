"""Bootstrap lowering from E4 source equations to first-order continuation rules."""

from .e4_source import MAX_ARITY, check_source, list_items
from .e6_reducer import Program, call_head
from .rewrite import Rule, Var, variables_in, wire
from .wire import require, root


class ClauseLowering:
    def __init__(self, index):
        self.index = index
        self.slots = {}
        self.calls = []
        self.parent = Var("k")

    def pattern(self, expression):
        tag, symbol, *tail = expression
        if tag == "p-lit":
            return symbol
        if tag == "p-var":
            if symbol not in self.slots:
                self.slots[symbol] = Var(f"v{len(self.slots)}")
            return self.slots[symbol]
        return (symbol, *(self.pattern(x) for x in list_items(tail[0], MAX_ARITY)))

    def expression(self, expression):
        tag, symbol, *tail = expression
        if tag == "e-lit":
            return symbol
        if tag == "e-var":
            return self.slots[symbol]
        children = tuple(self.expression(x) for x in list_items(tail[0], MAX_ARITY))
        if tag == "e-node":
            return (symbol, *children)
        result = Var(f"r{len(self.calls)}")
        self.calls.append((symbol, children, result))
        return result

    def compile(self, name, patterns, expression):
        lhs = (call_head(name), *(self.pattern(x) for x in patterns), self.parent)
        value = self.expression(expression)
        next_term = ("resume", self.parent, value)
        continuations = []
        for index in reversed(range(len(self.calls))):
            callee, arguments, result = self.calls[index]
            if next_term == ("resume", self.parent, result):
                k = self.parent
            else:
                live = sorted(variables_in(next_term) - {result.name})
                k = (f"continuation:{self.index}:{index}", *(Var(name) for name in live))
                lid = f"resume-{self.index}-{index}"
                continuations.append(checked_rule(lid, ("resume", k, result), next_term))
            next_term = (call_head(callee), *arguments, k)
        return (checked_rule(f"clause-{self.index}", lhs, next_term), *reversed(continuations))


def checked_rule(name, lhs, rhs):
    return Rule.load({"id": name, "lhs": wire(lhs), "rhs": wire(rhs)})


def lower(source):
    entry, clauses = check_source(source)
    require(all(len(patterns) < MAX_ARITY for _, patterns, _ in clauses), "E6_ARITY_LIMIT",
            "The lowered call needs a slot for its continuation")
    rules = tuple(rule for i, (name, patterns, expression) in enumerate(clauses)
                  for rule in ClauseLowering(i).compile(name, patterns, expression))
    package = Program(entry, root("e4-source", source), rules).wire()
    return Program.load(package).wire()


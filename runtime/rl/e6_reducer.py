"""Ordered E6 root rewriting on the Python reference path."""

from .e6_rules import HALT, Program, call_head
from .rewrite import instantiate, match
from .wire import require


class Reducer:
    """Try root patterns in artifact order and replace the matched root."""

    def __init__(self, program, allowance):
        self.by_head = {}
        for rule in program.rules:
            self.by_head.setdefault(rule.lhs[0], []).append(rule)
        self.entry = call_head(program.entry)
        self.allowance = allowance
        self.used = 0

    def invoke(self, arguments):
        term = (self.entry, *arguments, HALT)
        while not (isinstance(term, tuple) and len(term) == 3
                   and term[0] == "resume" and term[1] == HALT):
            require(self.used < self.allowance, "E6_REWRITE_LIMIT", "Root rewrite budget exceeded")
            require(isinstance(term, tuple), "INVALID_E6_STATE", "Expected a reducible root term")
            for rule in self.by_head.get(term[0], ()):
                bindings = {}
                if match(rule.lhs, term, bindings):
                    term = instantiate(rule.rhs, bindings)
                    self.used += 1
                    break
            else:
                require(False, "E6_NO_RULE", f"No rule matches root {term[0]}")
        return term[2]

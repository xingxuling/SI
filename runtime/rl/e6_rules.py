"""Static E6 rule pack admission, independent of a runtime reducer."""

from dataclasses import dataclass

from .rewrite import Rule
from .wire import digest, identifier, keys, require, root

FORMAT = "rl.e6-root-rules.v0.1-candidate"
MAX_RULES = 512
HALT = ("halt",)


def call_head(name):
    return f"call:{name}"


@dataclass(frozen=True)
class Program:
    entry: str
    source_ref: str
    rules: tuple

    @classmethod
    def load(cls, raw):
        keys(raw, "format entry sourceRef rules programRoot", "INVALID_E6_RULES")
        require(type(raw["rules"]) is list and 0 < len(raw["rules"]) <= MAX_RULES, "RULE_LIMIT",
                "Expected a bounded E6 rule list")
        entry = identifier(raw["entry"])
        rules = tuple(Rule.load(record) for record in raw["rules"])
        require(len({r.id for r in rules}) == len(rules), "RULE_CONFLICT", "Repeated E6 rule id")
        require(any(r.lhs[0] == call_head(entry) for r in rules), "UNDEFINED_FUNCTION",
                "Rule program has no entry")
        compiled = cls(entry, digest(raw["sourceRef"]), rules)
        require(raw == compiled.wire(), "INVALID_E6_RULES", "Noncanonical or changed E6 rule program")
        return compiled

    def body(self):
        return {"format": FORMAT, "entry": self.entry, "sourceRef": self.source_ref,
                "rules": [r.wire() for r in self.rules]}

    def wire(self):
        body = self.body()
        return {**body, "programRoot": root("e6-root-rules", body)}

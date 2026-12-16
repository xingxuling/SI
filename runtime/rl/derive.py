"""Finite positive rule packs and staged specialization of quoted templates."""

from dataclasses import dataclass

from .wire import digest, identifier, keys, require, root

RULES = "rl.rules.v0.1-candidate"
PATCH = "rl.patch.v0.1-candidate"
MAX_SYMBOLS = 128
MAX_RULES = 128


def specialize(template, bindings):
    """Replace explicit slot objects with identifier values, preserving the quoted template."""
    require(type(bindings) is dict, "INVALID_TEMPLATE", "Expected explicit bindings")
    for key, value in bindings.items():
        identifier(key)
        identifier(value)
    used = set()
    visits = 0

    def descend(value, depth):
        nonlocal visits
        visits += 1
        require(depth <= 32 and visits <= 1024, "TEMPLATE_LIMIT", "Template exceeds structural budget")
        if type(value) is dict:
            if set(value) == {"slot"}:
                name = identifier(value["slot"])
                require(name in bindings, "UNBOUND_SLOT", f"Missing slot {name}")
                used.add(name)
                return bindings[name]
            return {key: descend(item, depth + 1) for key, item in value.items()}
        if type(value) is list:
            return [descend(item, depth + 1) for item in value]
        require(value is None or type(value) in (str, int, bool), "INVALID_TEMPLATE",
                "Template contains an unsupported value")
        return value

    result = descend(template, 0)
    require(used == set(bindings), "INVALID_TEMPLATE", "Template bindings must match its slots")
    return result


@dataclass(frozen=True)
class Domain:
    symbols: tuple

    @classmethod
    def parse(cls, value):
        keys(value, "symbols")
        table = value["symbols"]
        require(type(table) is dict and 0 < len(table) <= MAX_SYMBOLS, "INVALID_DOMAIN",
                "Expected a bounded finite symbol table")
        return cls(tuple(sorted((identifier(k), identifier(v)) for k, v in table.items())))

    def wire(self):
        return {"symbols": dict(self.symbols)}

    @property
    def content_root(self):
        return root("domain", self.wire())

    def check(self, value):
        keys(value, "term sort", "INVALID_TERM")
        name = identifier(value["term"])
        sort = identifier(value["sort"])
        table = dict(self.symbols)
        require(name in table, "OUTSIDE_DOMAIN", f"Unknown symbol {name}")
        require(table[name] == sort, "TYPE_MISMATCH", f"Symbol {name} has sort {table[name]}")
        return name, sort


def term_wire(term):
    return {"term": term[0], "sort": term[1]}


@dataclass(frozen=True)
class Rule:
    id: str
    needs: tuple
    emits: tuple

    @classmethod
    def parse(cls, value, domain):
        keys(value, "id needs emits", "INVALID_RULE")
        needs = value["needs"]
        require(type(needs) is list and len(needs) <= MAX_SYMBOLS, "INVALID_RULE",
                "Rule premises must be a bounded list")
        premises = tuple(domain.check(item) for item in needs)
        require(len(set(premises)) == len(premises), "INVALID_RULE", "Repeated premises")
        return cls(identifier(value["id"]), tuple(sorted(premises)), domain.check(value["emits"]))

    def wire(self):
        return {"id": self.id, "needs": [term_wire(t) for t in self.needs],
                "emits": term_wire(self.emits)}


@dataclass(frozen=True)
class Pack:
    domain_root: str
    seed: tuple
    rules: tuple
    parent_root: str | None

    @classmethod
    def make(cls, domain, seed, rules, parent=None):
        require(type(seed) is list and len(seed) <= MAX_SYMBOLS, "INVALID_SEED", "Invalid seed")
        require(type(rules) is list and len(rules) <= MAX_RULES, "RULE_LIMIT", "Too many rules")
        seeds = tuple(domain.check(item) for item in seed)
        parsed = tuple(Rule.parse(item, domain) for item in rules)
        require(len({rule.id for rule in parsed}) == len(parsed), "RULE_CONFLICT", "Duplicate rule id")
        require(len(set(seeds)) == len(seeds), "INVALID_SEED", "Duplicate seed term")
        if parent is not None:
            digest(parent)
        return cls(domain.content_root, tuple(sorted(seeds)), tuple(sorted(parsed, key=lambda r: r.id)),
                   parent)

    def body(self):
        return {"format": RULES, "domainRoot": self.domain_root, "parentRef": self.parent_root,
                "seed": [term_wire(t) for t in self.seed], "rules": [r.wire() for r in self.rules]}

    @property
    def content_root(self):
        return root("rules", self.body())

    def wire(self):
        return {**self.body(), "rulesRoot": self.content_root}

    @classmethod
    def load(cls, value, domain):
        keys(value, "format domainRoot parentRef seed rules rulesRoot")
        require(value["format"] == RULES, "INVALID_RECORD", "Unknown rule pack format")
        pack = cls.make(domain, value["seed"], value["rules"], value["parentRef"])
        require(pack.wire() == value, "INVALID_ROOT", "Noncanonical or changed rule pack")
        return pack


def propose(parent, template, bindings, domain):
    require(parent.domain_root == domain.content_root, "OUTSIDE_DOMAIN", "Rule pack domain mismatch")
    new_rule = Rule.parse(specialize(template, bindings), domain)
    body = {"format": PATCH, "parentRef": parent.content_root, "domainRoot": domain.content_root,
            "generatorRoot": root("rule-generator", template), "bindings": dict(bindings),
            "deltas": [{"op": "addRule", "rule": new_rule.wire()}]}
    return {**body, "patchRoot": root("patch", body)}


def apply(parent, patch, domain, template):
    keys(patch, "format parentRef domainRoot generatorRoot bindings deltas patchRoot")
    require(patch["parentRef"] == parent.content_root, "STALE_PARENT", "Patch names another parent")
    require(propose(parent, template, patch["bindings"], domain) == patch, "INVALID_PATCH",
            "Patch fails reconstruction from its quoted generator")
    additions = [item["rule"] for item in patch["deltas"]]
    return Pack.make(domain, [term_wire(t) for t in parent.seed],
                     [r.wire() for r in parent.rules] + additions, parent.content_root)


def closure(pack):
    values = set(pack.seed)
    pending = list(pack.rules)
    derivations = []
    while pending:
        remaining = []
        for rule in pending:
            if all(term in values for term in rule.needs):
                new = rule.emits not in values
                values.add(rule.emits)
                derivations.append({"ruleRef": rule.id, "premises": [term_wire(t) for t in rule.needs],
                                    "result": term_wire(rule.emits), "first": new})
            else:
                remaining.append(rule)
        if len(remaining) == len(pending):
            break
        pending = remaining
    body = {"format": "rl.closure.v0.1-candidate", "rulesRoot": pack.content_root,
            "status": "SATURATED", "values": [term_wire(t) for t in sorted(values)],
            "derivations": derivations, "authority": "NONE"}
    return {**body, "resultRoot": root("closure", body)}


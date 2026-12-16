"""Deterministic, bounded first-order rewriting for the E3 candidate."""

from dataclasses import dataclass

from .wire import digest, identifier, keys, natural, require, root

PACK = "rl.rewrite-pack.v0.1-candidate"
RUN = "rl.rewrite-run.v0.1-candidate"
MAX_DEPTH = 64
MAX_NODES = 4096
MAX_RULES = 96
MAX_FUEL = 1024


@dataclass(frozen=True)
class Var:
    name: str


def term(wire, variables=False):
    size = 0

    def walk(value, depth):
        nonlocal size
        size += 1
        require(size <= MAX_NODES and depth < MAX_DEPTH, "TERM_LIMIT", "Term exceeds its structural limit")
        if type(value) is str:
            require(0 < len(value) <= 128, "INVALID_TERM", "Invalid atom size")
            return value
        if type(value) is dict and variables:
            keys(value, "var", "INVALID_TERM")
            return Var(identifier(value["var"]))
        require(type(value) is list and 0 < len(value) <= 33
                and type(value[0]) is str and 0 < len(value[0]) <= 128,
                "INVALID_TERM", "Expected an atom or a tagged term")
        return (value[0], *(walk(child, depth + 1) for child in value[1:]))

    return walk(wire, 0)


def wire(term_):
    size = 0

    def walk(value, depth):
        nonlocal size
        size += 1
        require(size <= MAX_NODES and depth < MAX_DEPTH, "TERM_LIMIT", "Rewrite result exceeds its limit")
        if isinstance(value, Var):
            return {"var": value.name}
        if isinstance(value, tuple):
            return [value[0], *(walk(child, depth + 1) for child in value[1:])]
        return value

    return walk(term_, 0)


def variables_in(term_):
    if isinstance(term_, Var):
        return {term_.name}
    if isinstance(term_, tuple):
        return set().union(*(variables_in(t) for t in term_[1:]))
    return set()


@dataclass(frozen=True)
class Rule:
    id: str
    lhs: tuple
    rhs: object

    @classmethod
    def load(cls, raw):
        keys(raw, "id lhs rhs", "INVALID_REWRITE_RULE")
        lhs, rhs = (term(raw[name], variables=True) for name in ("lhs", "rhs"))
        require(isinstance(lhs, tuple), "INVALID_REWRITE_RULE", "Left side needs a constructor")
        require(variables_in(rhs) <= variables_in(lhs), "UNBOUND_SLOT", "Unbound rewrite variable")
        return cls(identifier(raw["id"]), lhs, rhs)

    def wire(self):
        return {"id": self.id, "lhs": wire(self.lhs), "rhs": wire(self.rhs)}


@dataclass(frozen=True)
class Pack:
    rules: tuple
    parent_ref: str | None
    origin: tuple

    @classmethod
    def make(cls, records, parent_ref, origin):
        require(type(records) is list and 0 < len(records) <= MAX_RULES, "RULE_LIMIT", "Invalid rule count")
        rules = tuple(sorted((Rule.load(r) for r in records), key=lambda r: r.id))
        require(len({r.id for r in rules}) == len(rules), "RULE_CONFLICT", "Repeated rule id")
        require(len({r.lhs for r in rules}) == len(rules), "RULE_CONFLICT", "Repeated left side")
        if parent_ref is None:
            keys(origin, "kind surfaceRef seedRef", "INVALID_LINEAGE")
            require(origin["kind"] == "bootstrap", "INVALID_LINEAGE", "Invalid bootstrap origin")
            digest(origin["surfaceRef"])
            digest(origin["seedRef"])
        else:
            digest(parent_ref)
            keys(origin, "kind receiptRef", "INVALID_LINEAGE")
            require(origin["kind"] == "generation", "INVALID_LINEAGE", "Invalid generated origin")
            digest(origin["receiptRef"])
        return cls(rules, parent_ref, tuple(sorted(origin.items())))

    @classmethod
    def load(cls, raw):
        keys(raw, "format parentRef origin rules packRoot", "INVALID_REWRITE_PACK")
        value = cls.make(raw["rules"], raw["parentRef"], raw["origin"])
        require(raw == value.wire(), "INVALID_REWRITE_PACK", "Noncanonical or changed rewrite pack")
        return value

    def body(self):
        return {"format": PACK, "parentRef": self.parent_ref, "origin": dict(self.origin),
                "rules": [r.wire() for r in self.rules]}

    @property
    def content_root(self):
        return root("rewrite-pack", self.body())

    def wire(self):
        return {**self.body(), "packRoot": self.content_root}


def match(pattern, value, subst):
    if isinstance(pattern, Var):
        previous = subst.setdefault(pattern.name, value)
        return previous == value
    if isinstance(pattern, tuple):
        return (isinstance(value, tuple) and len(pattern) == len(value) and pattern[0] == value[0]
                and all(match(p, v, subst) for p, v in zip(pattern[1:], value[1:], strict=True)))
    return pattern == value


def instantiate(template, subst):
    if isinstance(template, Var):
        return subst[template.name]
    if isinstance(template, tuple):
        return (template[0], *(instantiate(child, subst) for child in template[1:]))
    return template


def step(term_, rules, path=()):
    if not isinstance(term_, tuple):
        return None
    for i, child in enumerate(term_[1:], 1):
        found = step(child, rules, (*path, i))
        if found is not None:
            updated, rule_id, actual_path = found
            return (*term_[:i], updated, *term_[i+1:]), rule_id, actual_path
    found = None
    for rule in rules.get(term_[0], ()):
        binding = {}
        if match(rule.lhs, term_, binding):
            require(found is None, "AMBIGUOUS_REWRITE", f"Overlapping rules at {path or 'root'}")
            found = (instantiate(rule.rhs, binding), rule.id, path)
    return found


def is_stuck(term_, rules):
    return isinstance(term_, tuple) and (
        term_[0] in rules or any(is_stuck(child, rules) for child in term_[1:]))


def run(pack, query, fuel=256):
    natural(fuel, MAX_FUEL, "fuel")
    current = term(query)
    initial = current
    rules = {}
    for rule in pack.rules:
        rules.setdefault(rule.lhs[0], []).append(rule)
    trace = []
    while True:
        found = step(current, rules)
        if found is None:
            status = "UNRESOLVED" if is_stuck(current, rules) else "NORMAL_FORM"
            break
        if len(trace) == fuel:
            status = "PAUSED_BUDGET"
            break
        changed, rule_id, path = found
        trace.append({"ruleId": rule_id, "path": list(path), "before": root("rewrite-term", wire(current)),
                      "after": root("rewrite-term", wire(changed))})
        current = changed
    body = {"format": RUN, "packRef": pack.content_root, "query": wire(initial), "fuel": fuel,
            "status": status, "value": wire(current), "trace": trace, "authority": "NONE"}
    return {**body, "runRoot": root("rewrite-run", body)}


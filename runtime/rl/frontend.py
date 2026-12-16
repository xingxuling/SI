"""Induce additive two-slot surface rules and lower them to the existing Shape carrier."""

from dataclasses import dataclass
from hashlib import sha256
import re

from .hello import MAX_LEAVES, MAX_SOURCE, ShapeParser, source_line
from .wire import Rejected, digest, identifier, keys, require, root

GRAMMAR = "rl.frontend-grammar.v0.1-candidate"
PATCH = "rl.frontend-patch.v0.1-candidate"
CORE = "rl.frontend-core.v0.1-candidate"
FRAME = "rl.two-shape-slots.v0.1-candidate"
PAIRS = ((0, 1), (1, 0))
MAX_PRODUCTIONS = 32
MAX_NODES = 1024
MAX_EXAMPLES = 32
REF = re.compile(r"[a-z][a-z0-9._-]{0,79}")


def marker(value):
    require(type(value) is str and 1 <= len(value) <= 24 and value.isalpha()
            and value not in ("根", "元"), "INVALID_MARKER",
            "Expected a fresh alphabetic marker of up to 24 characters")
    return value


@dataclass(frozen=True)
class Production:
    name: str
    order: tuple

    @classmethod
    def load(cls, data):
        keys(data, "marker template slots result order", "INVALID_GRAMMAR")
        order = data["order"]
        require(type(order) is list and all(type(i) is int for i in order) and tuple(order) in PAIRS,
                "INVALID_GRAMMAR", "Expected a permutation of two Shape slots")
        result = cls(marker(data["marker"]), tuple(order))
        require(result.wire() == data, "INVALID_GRAMMAR", "Unrecognized production template")
        return result

    def wire(self):
        return {"marker": self.name, "template": FRAME, "slots": ["Shape", "Shape"],
                "result": "Shape", "order": list(self.order)}

    @property
    def content_root(self):
        return root("frontend-production", self.wire())


@dataclass(frozen=True)
class Grammar:
    productions: tuple = ()
    parent: str | None = None

    @classmethod
    def load(cls, data):
        keys(data, "format parentRef productions grammarRoot", "INVALID_GRAMMAR")
        values = data["productions"]
        require(type(values) is list and len(values) <= MAX_PRODUCTIONS, "INVALID_GRAMMAR",
                "Too many productions")
        productions = tuple(sorted((Production.load(value) for value in values), key=lambda p: p.name))
        require(len({p.name for p in productions}) == len(productions), "SYMBOL_CONFLICT",
                "Repeated marker")
        parent = data["parentRef"]
        if parent is not None:
            digest(parent)
        result = cls(productions, parent)
        require(result.wire() == data, "INVALID_GRAMMAR", "Noncanonical or changed grammar")
        return result

    def body(self):
        return {"format": GRAMMAR, "parentRef": self.parent,
                "productions": [p.wire() for p in self.productions]}

    @property
    def content_root(self):
        return root("frontend-grammar", self.body())

    def wire(self):
        return {**self.body(), "grammarRoot": self.content_root}

    def add(self, production):
        require(len(self.productions) < MAX_PRODUCTIONS, "GRAMMAR_LIMIT", "Production limit reached")
        require(all(p.name != production.name for p in self.productions), "SYMBOL_CONFLICT",
                "A production already exists for this marker")
        return Grammar(tuple(sorted((*self.productions, production), key=lambda p: p.name)),
                       self.content_root)


class Limit:
    def __init__(self):
        self.nodes = 0

    def charge(self, depth):
        self.nodes += 1
        require(self.nodes <= MAX_NODES and depth < MAX_LEAVES, "FRONTEND_LIMIT",
                "Expression exceeds the node or nesting limit")


class Parser(ShapeParser):
    """Extend the P0 shape parser using a supplied grammar snapshot."""

    def __init__(self, line, grammar):
        super().__init__(line)
        self.limit = Limit()
        self.productions = {production.name: production for production in grammar.productions}

    def parse(self, depth=0):
        self.limit.charge(depth)
        self.space()
        start = self.position
        if self.line.startswith("@", start):
            name = REF.match(self.line, start + 1)
            require(name is not None, "INVALID_AST", "Expected a name after '@'")
            self.position = name.end()
            node = {"tag": "ref", "name": name.group()}
        else:
            end = start
            while end < len(self.line) and self.line[end].isalpha():
                end += 1
            name = self.line[start:end]
            if not name or name in ("根", "元"):
                return super().parse(depth)
            production = self.productions.get(name)
            require(production is not None, "UNKNOWN_PRODUCTION", f"Unknown marker {name!r}")
            self.position = end
            require(self.take("〔"), "INVALID_AST", "Expected '〔' after the marker")
            first = self.parse(depth + 1)
            require(self.take("｜"), "INVALID_AST", "Expected '｜' between the two slots")
            second = self.parse(depth + 1)
            require(self.take("〕"), "INVALID_AST", "Expected '〕' after the two slots")
            node = {"tag": "call", "marker": name, "productionRef": production.content_root,
                    "slots": [first, second]}
        return {**node, "span": [self.byte_positions[start], self.byte_positions[self.position]]}


def parse(raw, grammar):
    line = source_line(raw)
    parser = Parser(line, grammar)
    result = parser.parse()
    parser.space()
    require(parser.position == len(line), "INVALID_AST", "Unexpected token after the expression")
    return result


def pair(a, b):
    return {"op": "pair", "args": [a, b]}


def shape_code(value, limit, depth=0):
    limit.charge(depth)
    if type(value) is str and value in ("R", "M"):
        return {"op": "atom", "value": value}
    require(type(value) is list and len(value) == 3 and value[0] == "N", "TYPE_MISMATCH",
            "Expected an existing RL Shape value")
    return pair(shape_code(value[1], limit, depth + 1), shape_code(value[2], limit, depth + 1))


def checked_bindings(bindings):
    require(type(bindings) is dict and len(bindings) <= 64, "INVALID_BINDINGS",
            "Expected a bounded binding object")
    budget = Limit()
    for name, item in bindings.items():
        identifier(name)
        keys(item, "type value", "INVALID_BINDINGS")
        if item["type"] == "Shape":
            shape_code(item["value"], budget)
        else:
            require(item["type"] == "Number" and type(item["value"]) is int,
                    "TYPE_MISMATCH", "Bindings must be Shape or Number")
    return bindings


def lower(ast, grammar, bindings):
    productions = {p.name: p for p in grammar.productions}
    budget = Limit()

    def visit(node, depth):
        tag = node["tag"]
        if tag == "ref":
            binding = bindings.get(node["name"])
            require(binding is not None, "UNBOUND_REFERENCE", f"Missing binding @{node['name']}")
            require(binding["type"] == "Shape", "TYPE_MISMATCH", "A Shape slot received a Number")
            return shape_code(binding["value"], budget, depth)
        budget.charge(depth)
        if tag == "atom":
            return {"op": "atom", "value": "R" if node["role"] == "root" else "M"}
        if tag == "node":
            return pair(visit(node["left"], depth + 1), visit(node["right"], depth + 1))
        p = productions[node["marker"]]
        require(node["productionRef"] == p.content_root, "STALE_PRODUCTION",
                "AST production differs from the selected grammar version")
        values = [visit(slot, depth + 1) for slot in node["slots"]]
        left, right = p.order
        return pair(values[left], values[right])

    return visit(ast, 0)


def evaluate(code):
    budget = Limit()

    def visit(instruction, depth):
        budget.charge(depth)
        require(type(instruction) is dict, "INVALID_CORE", "Expected a CoreIR instruction")
        if instruction.get("op") == "atom":
            keys(instruction, "op value", "INVALID_CORE")
            require(instruction["value"] in ("R", "M"), "INVALID_CORE", "Unrecognized atom")
            return instruction["value"]
        keys(instruction, "op args", "INVALID_CORE")
        args = instruction["args"]
        require(instruction["op"] == "pair" and type(args) is list and len(args) == 2,
                "INVALID_CORE", "Expected a pair of instructions")
        return ["N", visit(args[0], depth + 1), visit(args[1], depth + 1)]

    return visit(code, 0)


def run(raw, grammar, bindings):
    bindings = checked_bindings(bindings)
    ast = parse(raw, grammar)
    code = lower(ast, grammar, bindings)
    body = {"format": CORE, "grammarRef": grammar.content_root,
            "sourceRef": sha256(raw).hexdigest(), "bindingsRef": root("frontend-bindings", bindings),
            "type": "Shape", "code": code}
    core = {**body, "coreRoot": root("frontend-core", body)}
    return {"format": "rl.frontend-result.v0.1-candidate", "status": "ACCEPTED",
            "ast": ast, "core": core, "value": evaluate(code), "authority": "NONE"}


def execute_core(core):
    keys(core, "format grammarRef sourceRef bindingsRef type code coreRoot", "INVALID_CORE")
    require(core["format"] == CORE and core["type"] == "Shape", "INVALID_CORE", "Unsupported CoreIR")
    for name in ("grammarRef", "sourceRef", "bindingsRef"):
        digest(core[name])
    value = evaluate(core["code"])
    body = {k: v for k, v in core.items() if k != "coreRoot"}
    require(core["coreRoot"] == root("frontend-core", body), "INVALID_CORE", "CoreIR hash mismatch")
    return {"status": "EXECUTED", "coreRoot": core["coreRoot"], "value": value, "authority": "NONE"}


def learn(parent, sample):
    keys(sample, "examples", "INVALID_EXAMPLES")
    examples = sample["examples"]
    require(type(examples) is list and 0 < len(examples) <= MAX_EXAMPLES, "INVALID_EXAMPLES",
            "Expected a bounded set of demonstrations")
    candidates = list(PAIRS)
    name = None
    provisional = None
    for example in examples:
        keys(example, "source value", "INVALID_EXAMPLES")
        source = example["source"]
        require(type(source) is str, "INVALID_EXAMPLES", "Expected textual demonstration")
        current = re.match(r"[ \t]*([^\W\d_]+)", source)
        require(current is not None, "INVALID_EXAMPLES", "Demonstrations must start with a marker")
        token = marker(current[1])
        if provisional is None:
            name = token
            provisional = parent.add(Production(name, PAIRS[0]))
        require(token == name, "INVALID_EXAMPLES", "One marker per induction batch")
        ast = parse(source.encode("utf-8"), provisional)
        require(ast["tag"] == "call" and ast["marker"] == name, "INVALID_EXAMPLES",
                "Demonstrations must be a call at the root")
        # The visible arguments must be understood by the prior grammar. The
        # newly proposed production cannot serve as evidence for its own rule.
        def old_only(node):
            if node["tag"] == "call":
                require(node["marker"] != name, "RECURSIVE_EXAMPLE",
                        "A new production cannot occur inside its training slots")
                for child in node["slots"]:
                    old_only(child)
            elif node["tag"] == "node":
                old_only(node["left"])
                old_only(node["right"])
        values = []
        for argument in ast["slots"]:
            old_only(argument)
            values.append(evaluate(lower(argument, parent, {})))
        expected = evaluate(shape_code(example["value"], Limit()))
        candidates = [(i, j) for i, j in candidates if ["N", values[i], values[j]] == expected]
    if len(candidates) != 1:
        reason = "AMBIGUOUS_PRODUCTION" if candidates else "NO_PRODUCTION_FITS"
        raise Rejected(reason, f"Surviving slot permutations: {candidates}")
    production = Production(name, candidates[0])
    body = {"format": PATCH, "parentRef": parent.content_root, "trainingRef": root("frontend-training", sample),
            "production": production.wire()}
    return {**body, "patchRoot": root("frontend-patch", body)}


def apply(parent, sample, patch):
    keys(patch, "format parentRef trainingRef production patchRoot", "INVALID_PATCH")
    require(patch["parentRef"] == parent.content_root, "STALE_PARENT", "Patch names another grammar")
    require(learn(parent, sample) == patch, "INVALID_PATCH", "Patch differs from replayed induction")
    return parent.add(Production.load(patch["production"]))


def rollback(child, parent):
    require(child.parent == parent.content_root, "STALE_PARENT", "Not the direct parent grammar")
    before, after = set(parent.productions), set(child.productions)
    require(before < after and len(after - before) == 1, "INVALID_LINEAGE",
            "Child must add precisely one production")
    return parent


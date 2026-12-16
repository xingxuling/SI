"""Bootstrap and inspect bounded generations. The rewrite pack generates the new clauses."""

from hashlib import sha256

from . import frontend, rewrite
from .wire import keys, require, root

MAX_NEW_RULES = 8


def boot(surface, seed):
    grammar = frontend.Grammar.load(surface)
    keys(seed, "format rules", "INVALID_SEED")
    require(seed["format"] == "rl.e3-seed.v0.1-candidate" and type(seed["rules"]) is list,
            "INVALID_SEED", "Unsupported G1 seed")
    inherited = []
    names = ({"var": "left"}, {"var": "right"})
    for production in grammar.productions:
        a, b = production.order
        inherited.append({"id": dispatch_id(production.name),
                          "lhs": ["dispatch", production.name, *names], "rhs": ["N", names[a], names[b]]})
    origin = {"kind": "bootstrap", "surfaceRef": grammar.content_root, "seedRef": root("e3-seed", seed)}
    return rewrite.Pack.make([*inherited, *seed["rules"]], None, origin)


def dispatch_id(name):
    return "dispatch-" + sha256(name.encode("utf-8")).hexdigest()[:24]


def quoted_term(code):
    require(type(code) is list and len(code) >= 2, "INVALID_QUOTE", "Expected a quoted term")
    kind, value, *args = code
    if kind in ("qatom", "qvar"):
        require(not args and type(value) is str, "INVALID_QUOTE", "Expected one quoted symbol")
        return value if kind == "qatom" else {"var": value}
    require(kind == "qterm" and type(value) is str, "INVALID_QUOTE", "Expected a quoted constructor")
    return [value, *(quoted_term(arg) for arg in args)]


def shape_template(term):
    if isinstance(term, rewrite.Var):
        return term.name in {"left", "right"}
    return (isinstance(term, tuple) and len(term) == 3 and term[0] == "N"
            and all(shape_template(child) for child in term[1:]))


def check_extension(rule):
    lhs = rule.lhs
    require(len(lhs) == 4 and lhs[0] == "dispatch" and type(lhs[1]) is str
            and lhs[2:] == (rewrite.Var("left"), rewrite.Var("right")),
            "INVALID_GENERATED_RULE", "The extension must have two Shape arguments")
    name = frontend.marker(lhs[1])
    require(rule.id == dispatch_id(name) and shape_template(rule.rhs),
            "INVALID_GENERATED_RULE", "The extension must produce a checked Shape template")
    return name


def emitted_rules(run):
    require(run["status"] == "NORMAL_FORM", "UNRESOLVED_GENERATION",
            "Generator has not reached an executable clause value")
    value = run["value"]
    require(type(value) is list and len(value) >= 2, "INVALID_GENERATED_RULE", "No quoted clause")
    clauses = value[1:] if value[0] == "bundle" else [value]
    require(0 < len(clauses) <= MAX_NEW_RULES, "RULE_LIMIT", "Invalid generated clause count")
    names = set()
    rules = []
    for clause in clauses:
        require(type(clause) is list and len(clause) == 3 and clause[0] == "clause",
                "INVALID_GENERATED_RULE", "Expected a quoted clause from the generator")
        lhs, rhs = (quoted_term(q) for q in clause[1:])
        require(type(lhs) is list and len(lhs) == 4 and type(lhs[1]) is str,
                "INVALID_GENERATED_RULE", "Bad quoted head")
        rule = rewrite.Rule.load({"id": dispatch_id(lhs[1]), "lhs": lhs, "rhs": rhs})
        name = check_extension(rule)
        require(name not in names, "SYMBOL_CONFLICT", "Repeated emitted marker")
        names.add(name)
        rules.append(rule)
    return rules


def adopt(parent, receipt):
    keys(receipt, "format packRef query fuel status value trace authority runRoot", "INVALID_RUN")
    require(receipt["packRef"] == parent.content_root, "STALE_PARENT", "Run is from another generation")
    replay = rewrite.run(parent, receipt["query"], receipt["fuel"])
    require(receipt == replay, "INVALID_RUN", "Run differs from replay of the parent generator")
    records = [r.wire() for r in (*parent.rules, *emitted_rules(replay))]
    return rewrite.Pack.make(records, parent.content_root, {"kind": "generation", "receiptRef": replay["runRoot"]})


def execute_mapping(pack, query, fuel):
    require(type(query) is list and len(query) == 4 and query[0] == "dispatch",
            "INVALID_MAPPING_QUERY", "Expected dispatch with a marker and two Shape arguments")
    frontend.marker(query[1])
    budget = frontend.Limit()
    for value in query[2:]:
        frontend.shape_code(value, budget)
    result = rewrite.run(pack, query, fuel)
    if result["status"] == "NORMAL_FORM":
        frontend.shape_code(result["value"], frontend.Limit())
    return result


def rollback(child, parent):
    require(child.parent_ref == parent.content_root, "STALE_PARENT", "Not the direct parent pack")
    inherited = set(parent.rules)
    rules = set(child.rules)
    added = rules - inherited
    require(inherited < rules and len(added) <= MAX_NEW_RULES, "INVALID_LINEAGE",
            "Child must be an additive bounded extension")
    for rule in added:
        check_extension(rule)
    return parent


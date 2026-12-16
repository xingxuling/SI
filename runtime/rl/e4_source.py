"""Validation and wire data for the candidate E4 first-order sublanguage."""

from .wire import identifier, require

SOURCE = "rl4-source"
BYTECODE = "rl4-stack-code"
NIL = "nil"
MAX_ARITY = 32
MAX_CLAUSES = 128
MAX_DATA_DEPTH = 160
MAX_DATA_NODES = 65_536
MAX_EXPR_DEPTH = 48
MAX_OPS = 512


def form(raw, tag, operands, code="INVALID_SOURCE"):
    require(type(raw) is list and len(raw) == operands + 1 and raw[0] == tag,
            code, f"Expected {tag} with {operands} operands")
    return raw[1:]


def atom(value, code="INVALID_SOURCE"):
    require(type(value) is str and 0 < len(value) <= 128, code, "Expected a bounded atom")
    return value


def list_items(value, maximum, code="INVALID_SOURCE"):
    items = []
    while value != NIL:
        left, value = form(value, "cons", 2, code)
        require(len(items) < maximum, code, "List exceeds its declared limit")
        items.append(left)
    return items


def linked(items):
    result = NIL
    for item in reversed(items):
        result = ["cons", item, result]
    return result


def check_data(term):
    frontier = [(term, 0)]
    size = 0
    while frontier:
        current, depth = frontier.pop()
        size += 1
        require(size <= MAX_DATA_NODES and depth <= MAX_DATA_DEPTH, "DATA_LIMIT",
                "Term exceeds the candidate data limit")
        if type(current) is str:
            atom(current, "INVALID_DATA")
        else:
            require(type(current) is list and 0 < len(current) <= MAX_ARITY + 1,
                    "INVALID_DATA", "Expected an atom or bounded tagged data")
            atom(current[0], "INVALID_DATA")
            frontier.extend((child, depth + 1) for child in current[1:])


def kind(raw):
    require(type(raw) is list and bool(raw), "INVALID_SOURCE", "Expected tagged source expression")
    return raw[0]


def check_pattern(raw, variables, depth=0):
    require(depth < MAX_EXPR_DEPTH, "SOURCE_LIMIT", "Pattern nesting limit reached")
    tag = kind(raw)
    if tag == "p-lit":
        atom(form(raw, tag, 1)[0])
    elif tag == "p-var":
        variables.add(identifier(form(raw, tag, 1)[0]))
    else:
        name, nested = form(raw, "p-node", 2)
        atom(name)
        for value in list_items(nested, MAX_ARITY):
            check_pattern(value, variables, depth + 1)


def check_expr(raw, signatures, variables, depth=0):
    require(depth < MAX_EXPR_DEPTH, "SOURCE_LIMIT", "Expression nesting limit reached")
    tag = kind(raw)
    if tag == "e-lit":
        atom(form(raw, tag, 1)[0])
    elif tag == "e-var":
        name = identifier(form(raw, tag, 1)[0])
        require(name in variables, "UNBOUND_VARIABLE", f"Variable {name} is not bound by a pattern")
    else:
        require(tag in ("e-node", "e-call"), "INVALID_SOURCE", "Unknown expression")
        name, items = form(raw, tag, 2)
        args = list_items(items, MAX_ARITY)
        if tag == "e-call":
            name = identifier(name)
            require(name in signatures, "UNDEFINED_FUNCTION", f"Undefined function {name}")
            require(len(args) == signatures[name], "ARITY_MISMATCH", f"Arity mismatch for {name}")
        else:
            atom(name)
        for arg in args:
            check_expr(arg, signatures, variables, depth + 1)


def check_source(source):
    check_data(source)
    entry, clauses = form(source, SOURCE, 2)
    identifier(entry)
    signatures = {}
    definitions = []
    for clause in list_items(clauses, MAX_CLAUSES):
        name, raw_patterns, expression = form(clause, "clause", 3)
        identifier(name)
        patterns = list_items(raw_patterns, MAX_ARITY)
        old_arity = signatures.setdefault(name, len(patterns))
        require(old_arity == len(patterns), "ARITY_MISMATCH", f"Inconsistent clause arity for {name}")
        definitions.append((name, patterns, expression))
    require(entry in signatures, "UNDEFINED_FUNCTION", "Source has no entry definition")
    for _, patterns, expression in definitions:
        variables = set()
        for pattern in patterns:
            check_pattern(pattern, variables)
        check_expr(expression, signatures, variables)
    return entry, definitions


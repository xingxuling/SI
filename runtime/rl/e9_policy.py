"""Specialize first-order RL equations to the Python value carrier used by E9."""

from collections import defaultdict
from dataclasses import dataclass

from .e4_source import MAX_ARITY, check_source, list_items
from .carrier_values import no_equation, pad, put, shape, try_field
from .wire import require, root


@dataclass(frozen=True)
class Intrinsic:
    arity: int
    emit: object


def foreign(name, arity):
    return Intrinsic(arity, lambda *args: f"{name}({', '.join(args)})")


INTRINSICS = {
    "zero": Intrinsic(0, lambda: "0"),
    "inc": Intrinsic(1, lambda x: f"({x} + 1)"),
    "dec": Intrinsic(1, lambda x: f"({x} - 1)"),
    "less": Intrinsic(2, lambda x, y: f"('yes' if {x} < {y} else 'no')"),
    "equal": Intrinsic(2, lambda x, y: f"('yes' if {x} == {y} else 'no')"),
    "get": Intrinsic(2, lambda seq, index: f"{seq}[{index}]"),
    "put": foreign("_put", 3),
    "pad": foreign("_pad", 2),
    "shape": foreign("_shape", 3),
    "try-field": foreign("_field", 2),
    "empty": Intrinsic(0, lambda: "()"),
    "prepend": Intrinsic(2, lambda x, xs: f"({x}, *{xs})"),
    "tag": Intrinsic(2, lambda tag, xs: f"({tag}, *{xs})"),
}


def patterns_at(pattern, location, bound, guards, known_tag=False):
    kind, name, *tail = pattern
    if kind == "p-var":
        if name in bound:
            guards.append(f"{bound[name]} == {location}")
        else:
            bound[name] = location
    elif kind == "p-lit":
        guards.append(f"{location} == {name!r}")
    else:
        children = list_items(tail[0], MAX_ARITY)
        if not known_tag:
            guards.append(f"type({location}) is tuple")
            guards.append(f"len({location}) == {len(children) + 1}")
            guards.append(f"{location}[0] == {name!r}")
        else:
            guards.append(f"len({location}) == {len(children) + 1}")
        for index, child in enumerate(children, 1):
            patterns_at(child, f"{location}[{index}]", bound, guards)


def expression(expr, bound, functions):
    kind, name, *tail = expr
    if kind == "e-var":
        return bound[name]
    if kind == "e-lit":
        return repr(name)
    args = [expression(item, bound, functions) for item in list_items(tail[0], MAX_ARITY)]
    if kind == "e-node":
        return "(" + ", ".join([repr(name), *args]) + ",)"
    if name in INTRINSICS:
        return INTRINSICS[name].emit(*args)
    return f"{functions[name]}({', '.join(args)})"


def split_first_tag(rows):
    """Hoist a tag test only when the first patterns have disjoint constructor tags."""
    first = [patterns[0] for patterns, _ in rows if patterns]
    if len(rows) <= 2 or len(first) != len(rows) or any(p[0] != "p-node" for p in first):
        return False
    return len({p[1] for p in first}) == len(rows)


def function(symbol, rows, functions):
    arguments = [f"x{i}" for i in range(len(rows[0][0]))]
    lines = [f"def {symbol}({', '.join(arguments)}):"]
    split = split_first_tag(rows)
    if split:
        lines.extend(["    if type(x0) is not tuple or not x0:", "        return _miss()", "    tag = x0[0]"])
    for patterns, body in rows:
        guards, bound = [], {}
        if split:
            guards.append(f"tag == {patterns[0][1]!r}")
        for index, (pattern, arg) in enumerate(zip(patterns, arguments, strict=True)):
            patterns_at(pattern, arg, bound, guards, known_tag=split and index == 0)
        returned = "return " + expression(body, bound, functions)
        if guards:
            lines.extend(["    if " + " and ".join(guards) + ":", "        " + returned])
        else:
            lines.append("    " + returned)
            return lines
    return [*lines, "    return _miss()"]


def load(source):
    entry, clauses = check_source(source)
    definitions = defaultdict(list)
    for name, patterns, expr in clauses:
        definitions[name].append((patterns, expr))
    require(entry == "start" and "step" in definitions
            and len(definitions["start"][0][0]) == 2 and len(definitions["step"][0][0]) == 7,
            "INVALID_E9_POLICY", "Expected the start/2 and step/7 carrier interface")
    for name, intrinsic in INTRINSICS.items():
        declared = definitions.pop(name, None)
        require(declared is not None and len(declared) == 1, "INVALID_E9_POLICY", f"Expected foreign {name}")
        formal, expr = declared[0]
        require(len(formal) == intrinsic.arity and all(p[0] == "p-var" for p in formal)
                and len({p[1] for p in formal}) == len(formal) and expr == ["e-lit", "host-intrinsic"],
                "INVALID_E9_POLICY", f"Invalid foreign declaration for {name}")
    functions = {name: f"f{i}" for i, name in enumerate(definitions)}
    generated = "\n".join(line for name, rows in definitions.items()
                          for line in function(functions[name], rows, functions))
    glob = {"__builtins__": {"type": type, "tuple": tuple, "len": len},
            "_put": put, "_pad": pad, "_shape": shape, "_field": try_field, "_miss": no_equation}
    exec(compile(generated, "<RL E9 carrier>", "exec"), glob)
    return glob[functions["start"]], glob[functions["step"]], root("e4-source", source)

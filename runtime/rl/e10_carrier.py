"""Materialize E10's typed carrier IR using a closed set of Python AST nodes."""

import ast

from .carrier_abi import FOREIGN, FORMAT, is_shape
from .carrier_values import no_equation
from .e4_source import MAX_ARITY, form
from .e7_primitives import MAX_FUNCTIONS, MAX_INSTRUCTIONS, MAX_REGISTERS
from .wire import digest, identifier, keys, natural, require, root

INVALID = "INVALID_E10_CARRIER"


def sequence(data, limit):
    remaining = limit
    while data != "nil":
        require(remaining > 0, INVALID, "Carrier sequence exceeds its limit")
        value, data = form(data, "cons", 2, INVALID)
        yield value
        remaining -= 1


def slot(index, ctx=ast.Load):
    index = natural(index, MAX_REGISTERS - 1, "carrier register")
    return ast.Name(id=f"r{index}", ctx=ctx())


def symbol(index):
    return f"f{natural(index, MAX_FUNCTIONS - 1, 'carrier function index')}"


def name(label):
    return ast.Name(id=label, ctx=ast.Load())


def call(label, *args):
    return ast.Call(func=name(label), args=list(args), keywords=[])


def constant(value):
    require(type(value) is str and 0 < len(value) <= 128, INVALID, "Invalid carrier literal")
    return ast.Constant(value=value)


def tag(node):
    require(type(node) is list and len(node) >= 1 and type(node[0]) is str, INVALID, "Invalid carrier node")
    return node[0]


class Materializer:
    def __init__(self, signatures):
        self.signatures = signatures
        self.environment = {"__builtins__": {}, "_shape": is_shape, "_miss": no_equation}

    def expr(self, node, depth):
        require(depth <= 160, INVALID, "Carrier expression exceeds nesting limit")
        kind = tag(node)
        fields = node[1:]
        if kind == "reg":
            index, = form(node, kind, 1, INVALID)
            return slot(index)
        if kind == "lit":
            value, = form(node, kind, 1, INVALID)
            return constant(value)
        if kind == "is-shape":
            value, label, count = form(node, kind, 3, INVALID)
            return call("_shape", self.expr(value, depth + 1), constant(label),
                        ast.Constant(value=natural(count, MAX_ARITY, "carrier constructor arity")))
        if kind == "eq":
            left, right = form(node, kind, 2, INVALID)
            return ast.Compare(left=self.expr(left, depth + 1), ops=[ast.Eq()],
                               comparators=[self.expr(right, depth + 1)])
        if kind == "item":
            obj, index = form(node, kind, 2, INVALID)
            return ast.Subscript(value=self.expr(obj, depth + 1),
                                 slice=ast.Constant(value=natural(index, MAX_ARITY, "carrier field index")),
                                 ctx=ast.Load())
        require(kind in {"invoke", "tuple"} and len(fields) == 2, INVALID, "Unknown carrier expression")
        label, operands = fields
        args = [self.expr(arg, depth + 1) for arg in sequence(operands, MAX_ARITY)]
        if kind == "tuple":
            return ast.Tuple(elts=[constant(label), *args], ctx=ast.Load())
        require(type(label) is int and self.signatures.get(label) == len(args), INVALID, "Bad carrier call target")
        return call(symbol(label), *args)

    def statements(self, data, depth=0):
        require(depth <= 160, INVALID, "Carrier block exceeds nesting limit")
        body = []
        for stmt in sequence(data, MAX_INSTRUCTIONS):
            kind = tag(stmt)
            if kind == "bind":
                dst, value = form(stmt, kind, 2, INVALID)
                body.append(ast.Assign(targets=[slot(dst, ast.Store)], value=self.expr(value, 0)))
            elif kind == "when":
                cond, inner = form(stmt, kind, 2, INVALID)
                body.append(ast.If(test=self.expr(cond, 0), body=self.statements(inner, depth + 1), orelse=[]))
            elif kind == "give":
                value, = form(stmt, kind, 1, INVALID)
                body.append(ast.Return(value=self.expr(value, 0)))
            else:
                form(stmt, "miss", 0, INVALID)
                body.append(ast.Return(value=call("_miss")))
        require(bool(body), INVALID, "Empty carrier block")
        return body

    def definition(self, row, index):
        kind, label, _, arity, body = row
        python_name = symbol(index)
        if kind == "extern":
            self.environment[python_name] = FOREIGN[label][1]
            return None
        return ast.FunctionDef(name=python_name, decorator_list=[], returns=None,
                               args=ast.arguments(posonlyargs=[], args=[ast.arg(arg=f"r{i}") for i in range(arity)],
                                                  kwonlyargs=[], kw_defaults=[], defaults=[]),
                               body=self.statements(body))


def load(artifact):
    keys(artifact, "format inputRoot emitterRoot mode unit carrierRoot", INVALID)
    require(artifact["format"] == FORMAT and artifact["mode"] in {"plain", "carrier"}, INVALID,
            "Unknown carrier format or mode")
    digest(artifact["inputRoot"])
    digest(artifact["emitterRoot"])
    fields = {k: v for k, v in artifact.items() if k != "carrierRoot"}
    require(root("e10-carrier", fields) == artifact["carrierRoot"], INVALID, "Carrier digest mismatch")
    raw, = form(artifact["unit"], "unit", 1, INVALID)
    rows, symbols = [], {}
    signatures = {}
    expected = set(FOREIGN) if artifact["mode"] == "carrier" else set()
    externs = set()
    for i, row in enumerate(sequence(raw, MAX_FUNCTIONS)):
        kind = tag(row)
        require(kind in {"extern", "def"}, INVALID, "Unknown carrier declaration")
        label, index, parameters, *remaining = form(row, kind, 3 if kind == "extern" else 4, INVALID)
        label = identifier(label)
        require(type(index) is int and i == index and label not in symbols, INVALID, "Bad function numbering")
        parameters = list(sequence(parameters, MAX_ARITY))
        arity = len(parameters)
        require(parameters == list(range(arity)), INVALID, "Bad parameter numbering")
        if kind == "extern":
            require(label in expected and FOREIGN[label][0] == arity, INVALID, "Unknown carrier foreign function")
            externs.add(label)
        signatures[index] = arity
        symbols[label] = index
        rows.append((kind, label, index, arity, remaining[0] if remaining else None))
    require(externs == expected, INVALID, "Missing foreign declarations")
    compiler = Materializer(signatures)
    tree = [compiler.definition(row, i) for i, row in enumerate(rows)]
    module = ast.fix_missing_locations(ast.Module(body=[fn for fn in tree if fn is not None], type_ignores=[]))
    exec(compile(module, "<RL E10 carrier>", "exec"), compiler.environment)
    return {label: compiler.environment[symbol(i)] for label, i in symbols.items()}

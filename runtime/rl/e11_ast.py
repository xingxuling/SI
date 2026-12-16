"""Generic CPython AST and namespace binding for RL-produced recipes."""

import ast

from .carrier_abi import FOREIGN, is_shape
from .carrier_values import no_equation
from .e7_primitives import MAX_FUNCTIONS, MAX_REGISTERS
from .wire import Rejected, require

INVALID = "INVALID_E11_RECIPE"
NODE_TYPES = {cls.__name__: cls for cls in (
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Name, ast.Load,
    ast.Store, ast.Call, ast.Constant, ast.Assign, ast.If, ast.Return,
    ast.Compare, ast.Eq, ast.Subscript, ast.Tuple,
)}


def fields(node, kind, arity):
    require(type(node) is tuple and len(node) == arity + 1 and node[0] == kind,
            INVALID, f"Expected an AST recipe {kind}")
    return node[1:]


def linked_values(seq):
    remaining = 65_536
    while seq != "nil":
        require(remaining > 0, INVALID, "AST recipe list exceeds the transport limit")
        item, seq = fields(seq, "cons", 2)
        remaining -= 1
        yield item


def symbol(node):
    role, index = fields(node, "symbol", 2)
    require(role in ("f", "r") and type(index) is int
            and 0 <= index < (MAX_FUNCTIONS if role == "f" else MAX_REGISTERS),
            INVALID, "Invalid symbolic AST name")
    return f"{role}{index}"


def materialize(recipe, depth=0):
    require(depth <= 220, INVALID, "AST recipe nesting exceeds the transport limit")
    if type(recipe) in (str, int):
        return recipe
    require(type(recipe) is tuple and len(recipe) > 0 and type(recipe[0]) is str,
            INVALID, "Expected a typed AST recipe")
    tag = recipe[0]
    if tag == "none":
        fields(recipe, "none", 0)
        return None
    if tag == "symbol":
        return symbol(recipe)
    if tag == "vec":
        sequence, = fields(recipe, tag, 1)
        return [materialize(item, depth + 1) for item in linked_values(sequence)]
    node_name, args = fields(recipe, "ast", 2)
    require(type(node_name) is str and node_name in NODE_TYPES, INVALID, "Unknown AST node")
    node = NODE_TYPES[node_name]
    values = [materialize(item, depth + 1) for item in linked_values(args)]
    require(len(values) == len(node._fields), INVALID, f"Unexpected CPython field count for {node_name}")
    return node(*values)


def module_tree(assembly):
    tree, _, _ = fields(assembly, "assembly", 3)
    try:
        return ast.fix_missing_locations(materialize(tree))
    except (TypeError, ValueError, RecursionError) as error:
        if isinstance(error, Rejected):
            raise
        raise Rejected(INVALID, "CPython rejected the AST recipe") from error


def install(assembly):
    _, exports, bindings = fields(assembly, "assembly", 3)
    environment = {"__builtins__": {}, "_shape": is_shape, "_miss": no_equation}
    for item in linked_values(bindings):
        label, key = fields(item, "foreign", 2)
        require(type(label) is str and label in FOREIGN, INVALID, "Unknown AST foreign binding")
        environment[symbol(key)] = FOREIGN[label][1]
    try:
        code = compile(module_tree(assembly), "<RL E11 carrier>", "exec")
    except (TypeError, ValueError, SyntaxError, RecursionError) as error:
        if isinstance(error, Rejected):
            raise
        raise Rejected(INVALID, "CPython rejected the AST recipe") from error
    exec(code, environment)
    entries = {}
    for item in linked_values(exports):
        label, key = fields(item, "export", 2)
        function = environment.get(symbol(key))
        require(type(label) is str and label not in entries and callable(function), INVALID, "Unbound AST export")
        entries[label] = function
    return entries

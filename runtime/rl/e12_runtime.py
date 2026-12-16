"""Transport RL-emitted words and wire the bytecode generator into the E11 loader."""

import dis

from .e11_loader import INVALID, assemble, binary, capsule, read_capsule
from .e12_code import FAULT, FORMAT, MAX_WORDS, entries
from .e8_runtime import thaw
from .wire import Rejected, require, root


def fields(node, tag, arity):
    require(type(node) is tuple and len(node) == arity + 1 and node[0] == tag,
            FAULT, f"Expected emitted {tag}")
    return node[1:]


def sequence(node):
    remaining = MAX_WORDS
    while node != "nil":
        require(remaining > 0, FAULT, "Emitted sequence exceeds its transport limit")
        item, node = fields(node, "cons", 2)
        remaining -= 1
        yield item


def encode(recipe, depth=0):
    require(depth <= 300, FAULT, "AST recipe nesting exceeds bytecode transport limit")
    if type(recipe) is int and recipe >= 0:
        return ("num", binary(recipe))
    if type(recipe) is tuple:
        return tuple(encode(part, depth + 1) for part in recipe)
    require(type(recipe) is str, FAULT, "Unexpected AST recipe scalar")
    return recipe


def number(node, limit=65_535):
    result, place = 0, 1
    while node != "z":
        require(type(node) is tuple and len(node) == 2 and node[0] in ("hi", "lo")
                and place <= max(1, limit), FAULT, "Malformed or excessive bytecode integer")
        bit, node = node
        if bit == "hi":
            result += place
        place <<= 1
    require(result <= limit, FAULT, "Bytecode integer exceeds its limit")
    return result


def constant(node):
    if node == ("none",):
        return None
    if type(node) is str:
        return node
    value, = fields(node, "num", 1)
    return number(value, (1 << 53) - 1)


def symbol(node):
    role, value = fields(node, "symbol", 2)
    require(role == "f", FAULT, "Expected a global function symbol")
    return f"f{constant(value)}"


def words(node):
    total, tree = fields(node, "code", 2)
    todo = [tree]
    raw = bytearray()
    while todo:
        part = todo.pop()
        if part == "empty-words":
            continue
        if type(part) is tuple and len(part) == 3 and part[0] == "words":
            todo.extend((part[2], part[1]))
        else:
            op, arg = fields(part, "word", 2)
            require(len(raw) < MAX_WORDS * 2, FAULT, "Too many emitted words")
            raw.extend((number(op, 255), number(arg, 255)))
    require(len(raw) == 2 * number(total), FAULT, "The RL word count disagrees with the emitted bytes")
    return raw.hex()


def pool(node):
    return [fields(item, "entry", 2)[0] for item in sequence(node)]


def function(node):
    index, arity, locals_, peak, code, g, k = fields(node, "function", 7)
    return {"name": f"f{number(index)}", "arity": number(arity), "locals": number(locals_), "stack": number(peak),
            "words": words(code), "consts": [constant(v) for v in pool(k)],
            "names": [v if type(v) is str else symbol(v) for v in pool(g)]}


def pack(program, recipe_root, generator_root):
    functions, exports, foreign = fields(program, "program", 3)
    links = [fields(item, "export", 2) for item in sequence(exports)]
    bindings = [fields(item, "foreign", 2) for item in sequence(foreign)]
    payload = {"format": FORMAT, "recipeRoot": recipe_root, "compilerRecipeRoot": generator_root,
               "functions": [function(row) for row in sequence(functions)],
               "exports": {label: symbol(key) for label, key in links},
               "foreign": {symbol(key): label for label, key in bindings}}
    return {**payload, "bytecodeRoot": root("e12-cpython311", payload)}


def recipe_root(assembly):
    return root("e11-ast-recipe", thaw(assembly))


def generate(compile_ast, assembly, generator_root):
    try:
        result = compile_ast(encode(assembly))
    except Rejected as error:
        if error.code == "E9_POLICY_NO_CLAUSE":
            raise Rejected("E12_UNSUPPORTED_AST", "The RL bytecode generator refused an AST recipe") from error
        raise
    except RecursionError as error:
        raise Rejected("E12_GENERATOR_LIMIT", "The RL bytecode generator exhausted CPython recursion") from error
    return pack(result, recipe_root(assembly), generator_root)


def seed(carrier, loader_capsule):
    from .e11_loader import Loader

    loader = Loader(loader_capsule)
    assembly = loader.recipe(carrier)
    compiled = loader.load(carrier)
    require(carrier["mode"] == "plain" and "compile-ast" in compiled, FAULT, "Missing RL bytecode generator")
    bytecode = generate(compiled["compile-ast"], assembly, recipe_root(assembly))
    entries(bytecode)
    return bytecode


class BytecodeLoader:
    def __init__(self, generator, loader_capsule, *, verifier=None):
        self.verifier = verifier
        exports = entries(generator, verifier=verifier)
        require("compile-ast" in exports, FAULT, "Bytecode generator lacks compile-ast export")
        self.compile_ast = exports["compile-ast"]
        self.generator_recipe = generator["recipeRoot"]
        self.generator_root = generator["bytecodeRoot"]
        loader_code = self.encode_assembly(read_capsule(loader_capsule))
        loaded = entries(loader_code, verifier=verifier)
        require("assemble" in loaded, INVALID, "Loader capsule lacks assemble entry")
        self.assemble = loaded["assemble"]
        self.root = loader_capsule["capsuleRoot"]
        self.loader_bytecode = loader_code

    def encode_assembly(self, assembly):
        return generate(self.compile_ast, assembly, self.generator_recipe)

    def bytecode(self, carrier):
        return self.encode_assembly(assemble(self.assemble, carrier))

    def load(self, carrier):
        return entries(self.bytecode(carrier), verifier=self.verifier)

    def regenerate(self, carrier):
        require(carrier["mode"] == "plain", INVALID, "Expected a plain loader declaration")
        return capsule(assemble(self.assemble, carrier), carrier)


def inspect(artifact, *, verifier=None):
    loaded = entries(artifact, verifier=verifier)
    return {"status": "VERIFIED", "bytecodeRoot": artifact["bytecodeRoot"],
            "recipeRoot": artifact["recipeRoot"], "exports": sorted(loaded),
            "functions": [{"name": entry["name"], "words": len(entry["words"]) // 4, "stack": entry["stack"],
                           "locals": entry["locals"]} for entry in artifact["functions"]],
            "instructions": sorted({instruction.opname for fn in loaded.values() if hasattr(fn, "__code__")
                                    and fn.__code__.co_filename == "<RL E12>"
                                    for instruction in dis.get_instructions(fn, show_caches=True)})}

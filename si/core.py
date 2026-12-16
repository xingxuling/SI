"""A neutral bounded S-expression reader and the SI candidate compiler."""
from copy import deepcopy
from dataclasses import dataclass
import json
import re

from .bridge import HERE, Backend, Rejected, read_json, require, root
from rl.e4_source import MAX_CLAUSES, check_source, linked, list_items
from rl.wire import digest, identifier, keys, natural


@dataclass(frozen=True)
class String:
    value: str


TOKEN = re.compile(r'[^\s();"]+')
FIELDS = {"quote", "closure", "clause", "join"}
BASE = {"quote": "quote", "clause": "clause"}


def parse(text):
    require(len(text) <= 65_536, "SI_INPUT", "Source exceeds the reader budget")
    stack = [[]]
    i = 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1
        elif c == ";":
            end = text.find("\n", i)
            i = len(text) if end < 0 else end + 1
        elif c == "(":
            require(len(stack) < 49, "SI_INPUT", "Too deeply nested")
            stack.append([])
            i += 1
        elif c == ")":
            require(len(stack) > 1, "SI_INPUT", "Unbalanced close delimiter")
            value = stack.pop()
            stack[-1].append(value)
            i += 1
        elif c == '"':
            try:
                value, i = json.JSONDecoder().raw_decode(text, i)
            except ValueError as error:
                raise Rejected("SI_INPUT", "Invalid quoted atom") from error
            stack[-1].append(String(value))
        else:
            token = TOKEN.match(text, i)
            require(token is not None, "SI_INPUT", "Unexpected character")
            stack[-1].append(token.group())
            i = token.end()
    require(len(stack) == 1 and len(stack[0]) == 1, "SI_INPUT", "Expected one balanced form")
    return stack[0][0]


def atom(x):
    value = x.value if isinstance(x, String) else x
    require(type(value) is str and 0 < len(value) <= 128, "SI_TERM", "Expected a nonempty bounded atom")
    return value


def plain(x):
    return [atom(x[0]), *(plain(v) for v in x[1:])] if type(x) is list and x else atom(x)


def quote(x):
    return ["e-node", x[0], linked([quote(v) for v in x[1:]])] if type(x) is list else ["e-lit", x]


def pattern(x):
    if type(x) is list and x:
        return ["p-node", atom(x[0]), linked([pattern(v) for v in x[1:]])]
    if type(x) is str and x.startswith("$"):
        return ["p-var", identifier(x[1:])]
    return ["p-lit", atom(x)]


def expr(x, forms, calls):
    if type(x) is list and x:
        head = atom(x[0])
        if head == "!" or head in calls or forms.get(head) == "join":
            if head == "!":
                require(len(x) >= 2, "SI_CALL", "Expected a call target")
                name, args = identifier(atom(x[1])), x[2:]
            else:
                name, args = calls.get(head, "join-r"), x[1:]
            return ["e-call", name, linked([expr(v, forms, calls) for v in args])]
        if forms.get(head) == "quote":
            require(len(x) == 2, "SI_FORM", "Point expects one object")
            return quote(plain(x[1]))
        require(forms.get(head) not in {"closure", "clause"}, "SI_FORM", "Use the form at its declaration or demand boundary")
        return ["e-node", head, linked([expr(v, forms, calls) for v in x[1:]])]
    if type(x) is str and x.startswith("$"):
        return ["e-var", identifier(x[1:])]
    return ["e-lit", atom(x)]


def read_module(value, forms, calls, *, imports=True):
    require(type(value) is list and len(value) >= 3 and value[0] == "module", "SI_MODULE", "Expected module")
    entry = identifier(atom(value[1]))
    rows = []
    for form in value[2:]:
        require(type(form) is list and form, "SI_MODULE", "Expected a declaration")
        name = atom(form[0])
        if name == "import":
            require(imports and form == ["import", "relations"], "SI_IMPORT", "Unknown or nested library")
            library = parse((HERE / "examples/relations.si").read_text(encoding="utf-8-sig"))
            rows.extend(read_module(library, BASE, {}, imports=False)[1])
            continue
        require(forms.get(name) == "clause" and len(form) == 4 and type(form[2]) is list,
                "SI_MODULE", "Expected a law declaration")
        rows.append(["clause", identifier(atom(form[1])), linked([pattern(p) for p in form[2]]),
                     expr(form[3], forms, calls)])
    return entry, rows


def lower(value, forms=None, calls=None):
    entry, rows = read_module(value, forms if forms is not None else BASE, calls or {})
    source = ["rl4-source", entry, linked(rows)]
    check_source(source)
    return source


def envelope(source, compiled, parent=None, origin=None, bindings=None):
    body = {"format": "si.image.v0.1-candidate", "source": source, "artifact": compiled["artifact"],
            "parent": parent, "origin": origin, "bindings": [[key, value] for key, value in sorted((bindings or {}).items())], "backend": "RL-E13",
            "compileFuel": compiled["primitiveFuel"]}
    return {**body, "imageRoot": root("si-image", body)}


class Session:
    def __init__(self, backend=None):
        self.backend = backend or Backend()
        spec = parse((HERE / "examples/bootstrap.si").read_text(encoding="utf-8-sig"))
        source = lower(spec)
        self.boot = self.backend.compile(source)
        labels = read_json(HERE / "examples/construction-labels.json")
        generated = self.backend.run(self.boot["artifact"], "make-surface", labels)["value"]
        require(type(generated) is list and generated[0] == "surface", "SI_BOOT", "Expected a generated surface")
        role_pairs = [(atom(row[1]), atom(row[2])) for row in generated[1:] if len(row) == 3 and row[0] == "form"]
        require(len(role_pairs) == 4 and len(dict(role_pairs)) == 4
                and {value for _, value in role_pairs} == FIELDS, "SI_BOOT", "Surface roles must be present exactly once")
        require(not set(BASE).intersection(dict(role_pairs)), "SI_BOOT", "Surface collides with the reader")
        self.forms = {**BASE, **dict(role_pairs)}
        self.surface = generated
        self.calls = {}
        self.current = None
        self.versions = {}

    def build(self, text):
        source = lower(parse(text), self.forms, self.calls)
        return envelope(source, self.backend.compile(source), origin=root("si-surface", self.surface))

    def adopt(self, image):
        keys(image, "format source artifact parent origin backend bindings compileFuel imageRoot", "SI_IMAGE")
        require(image["backend"] == "RL-E13", "SI_IMAGE", "Unexpected image backend")
        natural(image["compileFuel"], 100_000_000, "compile fuel")
        if image["parent"] is not None:
            digest(image["parent"])
        body = {k: v for k, v in image.items() if k != "imageRoot"}
        require(image["format"] == "si.image.v0.1-candidate" and image["imageRoot"] == root("si-image", body),
                "SI_IMAGE", "Image digest mismatch")
        replayed = self.backend.compile(image["source"])
        require(replayed["artifact"] == image["artifact"] and replayed["primitiveFuel"] == image["compileFuel"],
                "SI_IMAGE", "Image does not replay from its source")
        _, clauses = check_source(image["source"])
        functions = {name for name, _, _ in clauses}
        bindings = image["bindings"]
        require(type(bindings) is list and all(type(pair) is list and len(pair) == 2 and
                type(pair[0]) is str and type(pair[1]) is str for pair in bindings), "SI_IMAGE",
                "Invalid executable syntax binding shape")
        names = dict(bindings)
        require(len(names) == len(bindings) and all(atom(alias) == alias and
                alias not in self.forms and alias != "!" and target in functions
                for alias, target in names.items()), "SI_IMAGE", "Invalid executable syntax bindings")
        self.calls = names
        stored = deepcopy(image)
        self.versions[stored["imageRoot"]] = stored
        self.current = stored
        return deepcopy(stored)

    def run(self, args, entry=None, fuel=100_000):
        require(self.current is not None, "SI_NO_PROGRAM", "Load a module first")
        return self.backend.run(self.current["artifact"], entry or self.current["source"][1], args, fuel)

    def demand(self, entry, seed, fuel=100_000):
        require(self.current is not None, "SI_NO_PROGRAM", "Load a module first")
        current = self.current
        value = seed
        while True:
            if type(value) is list and value[0] == "halt":
                return
            result = self.backend.run(current["artifact"], entry, [value], fuel)
            value = result["value"]
            yield value, result["primitiveFuel"]

    def evaluate(self, text, fuel=100_000):
        require(self.current is not None, "SI_NO_PROGRAM", "Load a module first")
        name = "si-interactive-query"
        existing = list_items(self.current["source"][2], MAX_CLAUSES)
        require(all(row[1] != name for row in existing), "SI_CALL", "Reserved query export is present")
        source = ["rl4-source", name, linked([*existing, ["clause", name, "nil", expr(parse(text), self.forms, self.calls)]])]
        compiled = self.backend.compile(source)
        return self.backend.run(compiled["artifact"], name, [], fuel)

    def extend(self, generator, entry, arguments):
        require(self.current is not None, "SI_NO_PROGRAM", "Load the parent before evolving")
        parent = self.current
        result = self.backend.run(generator["artifact"], entry, arguments)
        value = result["value"]
        require(type(value) is list and len(value) == 4 and value[0] == "extension",
                "SI_GENERATION", "Expected an executable extension")
        _, alias, target, raw = value
        require(type(alias) is str and atom(alias) == alias and alias not in self.calls and
                alias not in self.forms and alias != "!", "SI_GENERATION", "Syntax binding already exists")
        identifier(target)
        additions = generated_rows(raw)
        existing = list_items(parent["source"][2], MAX_CLAUSES)
        added_names = {row[1] for row in additions}
        require(target in added_names and not added_names.intersection(row[1] for row in existing),
                "SI_GENERATION", "Generated rules must have fresh function targets")
        source = ["rl4-source", parent["source"][1], linked([*existing, *additions])]
        origin = {"generator": generator["imageRoot"], "entry": entry, "arguments": arguments,
                  "valueRoot": root("si-emission", value), "execution": result}
        artifact = envelope(source, self.backend.compile(source), parent["imageRoot"], origin,
                            {**self.calls, alias: target})
        self.adopt(artifact)
        return artifact

    def rollback(self):
        require(self.current is not None and self.current["parent"] in self.versions, "SI_LINEAGE", "Direct parent is unavailable")
        current = self.versions[self.current["parent"]]
        return self.adopt(current)


def generated_rows(raw):
    definitions = []
    for row in list_items(raw, MAX_CLAUSES, "SI_GENERATION"):
        require(type(row) is list and len(row) == 4 and row[0] == "decl"
                and type(row[2]) is list and row[2][0:1] == ["params"], "SI_GENERATION", "Malformed emitted law")
        _, name, params, body = row
        definitions.append(["clause", identifier(name), linked([pattern(p) for p in params[1:]]), expr(body, BASE, {})])
    require(definitions, "SI_GENERATION", "Expected generated rules")
    return definitions


def compile_generated(backend, program, origin=None):
    require(type(program) is list and len(program) == 3 and program[0] == "program",
            "SI_GENERATION", "Expected a generated program")
    source = ["rl4-source", identifier(program[1]), linked(generated_rows(program[2]))]
    return envelope(source, backend.compile(source), origin=origin)

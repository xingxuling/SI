"""A stage boundary for checked finite functions. Only the data code is executable."""

from dataclasses import dataclass

from .derive import specialize
from .wire import digest, identifier, keys, require, root

FORMAT = "rl.code.finite-function.v0.1-candidate"


def finite_names(raw):
    require(type(raw) is list and 0 < len(raw) <= 128, "TYPE_MISMATCH",
            "Expected a finite nonempty carrier")
    names = [identifier(k) for k in raw]
    require(len(names) == len(set(names)), "TYPE_MISMATCH", "Carrier contains duplicates")
    return tuple(sorted(names))


@dataclass(frozen=True)
class Function:
    domain: tuple
    codomain: tuple
    rows: tuple

    @classmethod
    def parse(cls, value):
        keys(value, "domain codomain table")
        src, dst = finite_names(value["domain"]), finite_names(value["codomain"])
        table = value["table"]
        require(type(table) is dict and set(table) == set(src), "TYPE_MISMATCH",
                "Function must define exactly one output per source member")
        require(all(identifier(y) in dst for y in table.values()), "TYPE_MISMATCH",
                "Function output outside its codomain")
        return cls(src, dst, tuple(sorted(table.items())))

    def wire(self):
        return {"domain": list(self.domain), "codomain": list(self.codomain), "table": dict(self.rows)}


def reify(function, parent_code=None):
    if parent_code is not None:
        digest(parent_code)
    body = {"format": FORMAT, "stage": "QUOTED_FINITE", "parentCodeRef": parent_code,
            "functionRef": root("finite-function", function.wire()), "body": function.wire()}
    return {**body, "codeRoot": root("finite-code", body)}


def check_code(value):
    keys(value, "format stage parentCodeRef functionRef body codeRoot")
    function = Function.parse(value["body"])
    require(reify(function, value["parentCodeRef"]) == value, "INVALID_CODE",
            "Code hash, stage, format, or signature mismatch")
    return function


def execute(value, symbol):
    function = check_code(value)
    table = dict(function.rows)
    identifier(symbol)
    require(symbol in table, "OUTSIDE_DOMAIN", "Argument outside the code domain")
    return {"format": "rl.code-result.v0.1-candidate", "codeRoot": value["codeRoot"],
            "input": symbol, "value": table[symbol], "authority": "NONE"}


def transform(code, template, bindings):
    function = check_code(code)
    edit = keys(specialize(template, bindings), "argument result")
    argument, output = identifier(edit["argument"]), identifier(edit["result"])
    require(argument in function.domain and output in function.codomain,
            "TYPE_MISMATCH", "Edited row does not fit the quoted signature")
    data = function.wire()
    data["table"][argument] = output
    return reify(Function.parse(data), code["codeRoot"])


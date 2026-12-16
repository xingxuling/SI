"""Carrier envelopes and scalar transport for the RL-defined loader."""

import ast

from .carrier_abi import FOREIGN, FORMAT
from .e10_runtime import legacy_loader
from .e4_source import linked
from .e8_runtime import freeze, thaw
from .wire import Rejected, digest, keys, require, root

CAPSULE = "rl.e11-loader.v0.1-candidate"
INVALID = "INVALID_E11_IR"


def binary(n):
    if n == 0:
        return "z"
    return ("hi" if n & 1 else "lo", binary(n >> 1))


def spelling(text):
    if len(text) > 80:
        return "unscanned"
    classes = []
    for char in text:
        if "a" <= char <= "z":
            classes.append("lower")
        elif "0" <= char <= "9" or char in "._-":
            classes.append("rest")
        else:
            classes.append("other")
    return freeze(linked(classes))


def quote(value, depth=0):
    require(depth <= 320, "E11_WIRE_LIMIT", "Carrier input exceeds transport nesting limit")
    if type(value) is int and value >= 0:
        return ("num", value, binary(value))
    if type(value) is str:
        return ("text", value, binary(len(value)), spelling(value))
    if type(value) is list and value and type(value[0]) is str:
        return (value[0], *(quote(part, depth + 1) for part in value[1:]))
    return ("unsupported-wire-value",)


def envelope(artifact):
    keys(artifact, "format inputRoot emitterRoot mode unit carrierRoot", INVALID)
    require(artifact["format"] == FORMAT, INVALID, "Unknown carrier envelope")
    digest(artifact["inputRoot"])
    digest(artifact["emitterRoot"])
    fields = {k: value for k, value in artifact.items() if k != "carrierRoot"}
    require(root("e10-carrier", fields) == artifact["carrierRoot"], INVALID, "Carrier digest mismatch")


def assemble(function, artifact):
    envelope(artifact)
    foreign = [("allowed", label, binary(arity)) for label, (arity, _) in FOREIGN.items()]
    try:
        return function(quote(artifact["unit"]), artifact["mode"], freeze(linked(foreign)))
    except Rejected as error:
        if error.code == "E9_POLICY_NO_CLAUSE":
            raise Rejected(INVALID, "The RL loader refused the carrier structure or contract") from error
        raise
    except RecursionError as error:
        raise Rejected("E11_LOADER_LIMIT", "The RL loader exhausted CPython recursion") from error


def capsule(assembly, loader):
    data = {"format": CAPSULE, "loaderCarrierRoot": loader["carrierRoot"],
            "loaderRegisterRoot": loader["inputRoot"], "recipe": thaw(assembly)}
    return {**data, "capsuleRoot": root("e11-loader", data)}


def seed(loader):
    exports = legacy_loader(loader)
    require(loader["mode"] == "plain" and "assemble" in exports, INVALID, "Expected the RL loader entry")
    return capsule(assemble(exports["assemble"], loader), loader)


def read_capsule(boot):
    keys(boot, "format loaderCarrierRoot loaderRegisterRoot recipe capsuleRoot", INVALID)
    require(boot["format"] == CAPSULE, INVALID, "Unknown loader capsule format")
    digest(boot["loaderCarrierRoot"])
    digest(boot["loaderRegisterRoot"])
    fields = {k: value for k, value in boot.items() if k != "capsuleRoot"}
    require(root("e11-loader", fields) == boot["capsuleRoot"], INVALID, "Loader capsule digest mismatch")
    return freeze(boot["recipe"])


class Loader:
    def __init__(self, boot):
        from .e11_ast import install

        entries = install(read_capsule(boot))
        require("assemble" in entries, INVALID, "Loader capsule lacks assemble entry")
        self.assemble = entries["assemble"]
        self.root = boot["capsuleRoot"]

    def recipe(self, artifact):
        return assemble(self.assemble, artifact)

    def load(self, artifact):
        from .e11_ast import install

        return install(self.recipe(artifact))

    def proof(self, artifact):
        from .e11_ast import module_tree

        assembly = self.recipe(artifact)
        nodes = module_tree(assembly)
        return {"status": "ASSEMBLED", "carrierRoot": artifact["carrierRoot"], "loaderRoot": self.root,
                "recipeRoot": root("e11-ast-recipe", thaw(assembly)),
                "astRoot": root("e11-cpython-ast", ast.dump(nodes, include_attributes=False)),
                "astNodes": sum(1 for _ in ast.walk(nodes))}

    def regenerate(self, loader):
        require(loader["mode"] == "plain", INVALID, "Expected a plain loader declaration")
        return capsule(self.recipe(loader), loader)

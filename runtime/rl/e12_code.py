"""Validate, bind, and run raw CPython 3.11 words emitted by RL."""

import dis
import sys
import types

from .carrier_abi import FOREIGN, is_shape
from .carrier_values import no_equation
from .e4_source import MAX_ARITY
from .e7_primitives import MAX_FUNCTIONS, MAX_REGISTERS
from .wire import Rejected, digest, identifier, keys, natural, require, root

FORMAT = "rl.e12-cpython311.v0.1-candidate"
FAULT = "INVALID_E12_BYTECODE"
MAX_WORDS = 65_535
MAX_STACK = 512
# This profile also makes a version mismatch fail before a CodeType is created.
ABI = {
    "RESUME": (151, 0), "EXTENDED_ARG": (144, 0), "CACHE": (0, 0),
    "LOAD_CONST": (100, 0), "LOAD_FAST": (124, 0), "STORE_FAST": (125, 0), "LOAD_GLOBAL": (116, 5),
    "POP_JUMP_FORWARD_IF_FALSE": (114, 0), "BUILD_TUPLE": (102, 0),
    "COMPARE_OP": (107, 2), "BINARY_SUBSCR": (25, 4),
    "PRECALL": (166, 1), "CALL": (171, 4), "RETURN_VALUE": (83, 0),
}
BRANCH = "POP_JUMP_FORWARD_IF_FALSE"


def require_abi():
    require(sys.implementation.name == "cpython" and sys.version_info[:2] == (3, 11),
            "E12_UNSUPPORTED_ABI", "Expected CPython 3.11")
    require(all(dis.opmap.get(name) == value and dis._inline_cache_entries[value] == caches
                for name, (value, caches) in ABI.items()), "E12_UNSUPPORTED_ABI", "CPython opcode profile differs")


def decode(code):
    from .e12_verify import decode as decode_reference

    return decode_reference(code)


def entries(artifact, *, verifier=None):
    if verifier is None:
        from .e12_verify import verify

        verifier = verify
    require_abi()
    keys(artifact, "format recipeRoot compilerRecipeRoot functions exports foreign bytecodeRoot", FAULT)
    require(artifact["format"] == FORMAT, FAULT, "Unexpected bytecode format")
    digest(artifact["recipeRoot"])
    digest(artifact["compilerRecipeRoot"])
    body = {k: v for k, v in artifact.items() if k != "bytecodeRoot"}
    require(root("e12-cpython311", body) == artifact["bytecodeRoot"], FAULT, "Bytecode digest mismatch")
    require(type(artifact["functions"]) is list and 0 < len(artifact["functions"]) <= MAX_FUNCTIONS, FAULT,
            "Invalid function table")
    require(type(artifact["foreign"]) is dict and type(artifact["exports"]) is dict, FAULT, "Invalid link tables")
    native = {"__builtins__": {}, "_shape": is_shape, "_miss": no_equation}
    signatures = {"_shape": 3, "_miss": 0}
    for symbol, label in artifact["foreign"].items():
        require(type(label) is str and label in FOREIGN and internal(symbol) and symbol not in signatures,
                FAULT, "Invalid foreign alias")
        arity, target = FOREIGN[label]
        signatures[symbol] = arity
        native[symbol] = target
    for row in artifact["functions"]:
        keys(row, "name arity locals stack words consts names", FAULT)
        name = row["name"]
        require(internal(name) and name not in signatures, FAULT, "Invalid internal function symbol")
        arity = natural(row["arity"], MAX_ARITY, "bytecode arity")
        require(natural(row["locals"], MAX_REGISTERS, "bytecode local count") >= arity, FAULT, "Too few local slots")
        require(natural(row["stack"], MAX_STACK, "bytecode stack peak") > 0, FAULT, "Empty stack bound")
        signatures[name] = arity
    prepared = []
    for row in artifact["functions"]:
        consts, names, words = row["consts"], row["names"], row["words"]
        require(type(consts) is list and consts and consts[0] is None
                and all(type(k) in (int, str) for k in consts[1:]), FAULT, "Invalid constant pool")
        require(type(names) is list and all(type(n) is str and n in signatures for n in names), FAULT,
                "Invalid global name pool")
        require(type(words) is str and 0 < len(words) <= 4 * MAX_WORDS and len(words) % 4 == 0, FAULT,
                "Invalid word encoding")
        try:
            code = bytes.fromhex(words)
        except ValueError as error:
            raise Rejected(FAULT, "Invalid hexadecimal word encoding") from error
        require(code.hex() == words, FAULT, "Noncanonical hexadecimal words")
        verifier(code, row, names, signatures)
        prepared.append((row, code))
    for row, code in prepared:
        consts, names = row["consts"], row["names"]
        label = row["name"]
        obj = types.CodeType(row["arity"], 0, 0, row["locals"], row["stack"], 3,
                             code, tuple(consts), tuple(names), tuple(f"r{i}" for i in range(row["locals"])),
                             "<RL E12>", label, label, 1, b"", b"")
        native[label] = types.FunctionType(obj, native, label)
    result = {}
    for name, alias in artifact["exports"].items():
        identifier(name)
        require(internal(alias) and alias in native, FAULT, "Unbound bytecode export")
        result[name] = native[alias]
    return result


def internal(symbol):
    return (type(symbol) is str and symbol.startswith("f") and symbol[1:].isascii()
            and symbol[1:].isdigit() and len(symbol) <= 4
            and symbol == f"f{int(symbol[1:])}" and int(symbol[1:]) < MAX_FUNCTIONS)

"""Transport CPython wordcode to the RL verifier, then bind validated programs."""

from .e11_loader import binary
from .e12_code import ABI, entries
from .wire import Rejected, require

FAULT = "INVALID_E13_BYTECODE"
VERIFIER_BOOT_ROOT = "051fc47183ceb2b0a8e2dc702fde79ef1171246bc1a0cb19573ac845260f87c5"
WORD_PROFILE = {opcode: (name, binary(cache)) for name, (opcode, cache) in ABI.items()}
BYTE_FACTS = tuple(binary(i) for i in range(256))


def _verified_seed_row(code, row, names, signatures):
    """The exact linked seed is authenticated before this bootstrap bypass runs."""


def word_stream(code):
    result = "nil"
    for cursor in range(len(code) - 2, -1, -2):
        name, caches = WORD_PROFILE.get(code[cursor], ("unknown-word", "z"))
        item = ("word", binary(cursor // 2), name, BYTE_FACTS[code[cursor + 1]], caches)
        result = ("cons", item, result)
    return result


def context(row, names, signatures):
    declared = "nil"
    for i in range(len(names) - 1, -1, -1):
        declared = ("cons", ("function", binary(i), binary(signatures[names[i]])), declared)
    return ("context", binary(row["locals"]), binary(len(row["consts"])), declared, binary(row["stack"]))


class Verifier:
    def __init__(self, seed):
        require(type(seed) is dict and seed.get("bytecodeRoot") == VERIFIER_BOOT_ROOT, "E13_UNKNOWN_VERIFIER",
                "Expected the pinned RL verifier seed")
        kernel = entries(seed, verifier=_verified_seed_row)
        self.start, self.decode, self.advance, self.finish = (kernel[entry] for entry in
                                                              ("start", "decode", "advance", "finish"))
        self.root = seed["bytecodeRoot"]
        self.functions = 0
        self.instructions = 0

    def verify(self, code, row, names, signatures):
        stream = word_stream(code)
        env = context(row, names, signatures)
        state = self.start(binary(row["arity"]))
        checked = 0
        stage = "word layout"
        try:
            while stream != "nil":
                stage = "word layout"
                status, instruction, remainder = self.decode(stream)
                checked += 1
                require(status == "decoded" and remainder is not stream and checked <= len(code) // 2, FAULT,
                        "RL decoder did not produce a bounded instruction stream")
                stage = "operands, call pairing or dataflow"
                state = self.advance(instruction, env, state)
                stream = remainder
            stage = "control-flow closure"
            require(self.finish(state) == "verified", FAULT, "RL verifier did not return verification")
        except Rejected as error:
            if error.code == "E9_POLICY_NO_CLAUSE":
                raise Rejected(FAULT, f"RL rejected {row['name']} during {stage}") from error
            raise
        except RecursionError as error:
            raise Rejected("E13_VERIFIER_LIMIT", "RL verification exceeded CPython recursion") from error
        self.functions += 1
        self.instructions += checked

    def entries(self, artifact):
        return entries(artifact, verifier=self.verify)

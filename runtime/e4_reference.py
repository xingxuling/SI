"""Independent E4 oracle: interpret source equations directly, without bytecode or RL imports."""

import argparse
import json
from pathlib import Path


class ReferenceRefusal(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def unpack(value):
    if value == "nil":
        return ()
    head, first, rest = value
    if head != "cons":
        raise ReferenceRefusal("INVALID_SOURCE")
    return (first,) + unpack(rest)


def run(module, arguments):
    _, entry, clauses = module
    # Keep source order so an earlier, more general clause can shadow a later one.
    definitions = unpack(clauses)
    remaining = 20_000

    def bind(pattern, value, env):
        tag, name, *more = pattern
        if tag == "p-lit":
            return name == value
        if tag == "p-var":
            if name not in env:
                env[name] = value
                return True
            return env[name] == value
        if tag != "p-node" or not isinstance(value, list) or name != value[0]:
            return False
        nested = unpack(more[0])
        return len(nested) == len(value) - 1 and all(
            bind(p, x, env) for p, x in zip(nested, value[1:], strict=True)
        )

    def solve(expr, env):
        form, symbol, *children = expr
        if form == "e-lit":
            return symbol
        if form == "e-var":
            return env[symbol]
        values = [solve(child, env) for child in unpack(children[0])]
        if form == "e-node":
            return [symbol, *values]
        if form == "e-call":
            return evaluate(symbol, values)
        raise ReferenceRefusal("INVALID_SOURCE")

    def evaluate(name, args):
        nonlocal remaining
        if remaining <= 0:
            raise ReferenceRefusal("REFERENCE_LIMIT")
        remaining -= 1
        for _, fname, raw_patterns, body in definitions:
            if name == fname:
                patterns = unpack(raw_patterns)
                if len(patterns) != len(args):
                    raise ReferenceRefusal("ARITY_MISMATCH")
                env = {}
                if all(bind(p, value, env) for p, value in zip(patterns, args, strict=True)):
                    return solve(body, env)
        raise ReferenceRefusal("NO_MATCH")

    try:
        return {"status": "EXECUTED", "value": evaluate(entry, arguments)}
    except ReferenceRefusal as error:
        return {"status": "REFUSED", "code": error.code}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("arguments", type=Path)
    args = parser.parse_args()
    read = lambda path: json.loads(path.read_text(encoding="utf-8"))
    result = run(read(args.source), read(args.arguments))
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()


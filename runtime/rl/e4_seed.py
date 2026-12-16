"""Stage 0 only: direct Python lowering from candidate RL source to stack code."""

from .e4_source import BYTECODE, MAX_ARITY, check_source, linked, list_items


def compile_seed(source):
    entry, definitions = check_source(source)

    def pattern(raw):
        tag, value, *children = raw
        if tag == "p-lit":
            yield ["match-lit", value]
        elif tag == "p-var":
            yield ["bind", value]
        else:
            yield ["enter", value]
            for child in list_items(children[0], MAX_ARITY):
                yield from pattern(child)
            yield ["leave"]

    def expression(raw):
        tag, value, *children = raw
        if tag == "e-lit":
            yield ["push", value]
        elif tag == "e-var":
            yield ["load", value]
        else:
            yield ["mark"]
            for child in list_items(children[0], MAX_ARITY):
                yield from expression(child)
            yield ["build" if tag == "e-node" else "invoke", value]

    return [BYTECODE, entry, linked([
        ["function", name, linked([op for pat in patterns for op in pattern(pat)]),
         linked(list(expression(body)))]
        for name, patterns, body in definitions
    ])]


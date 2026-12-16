"""Independent finite oracles. This module does not call the SI/RL executors."""


def join(a, b):
    return frozenset((x, z) for x, y in a for q, z in b if y == q)


def inverse(relation):
    return frozenset((y, x) for x, y in relation)


def closure(seed, operations):
    states = {seed}
    while True:
        after = states | {inverse(r) for r in states if "inverse" in operations}
        if "join" in operations:
            after |= {join(a, b) for a in states for b in states}
        if states == after:
            return states
        states = after


def nat(value):
    result = "z"
    for _ in range(value):
        result = ["s", result]
    return result


def reference_tape(spec, limit):
    transitions = {(row[1], row[2]): (row[3], row[4], row[5])
                   for row in spec["transitions"] if row[0] == "move"}
    halts = {row[1] for row in spec["transitions"] if row[0] == "halt-state"}
    _, state, left, head, right = spec["initial"]

    def unpack(cells):
        line = []
        while cells != "nil":
            _, item, cells = cells
            line.append(item)
        return line

    def pack(line):
        cells = "nil"
        for item in reversed(line):
            cells = ["cons", item, cells]
        return cells

    lower, upper = unpack(left), unpack(right)
    frames = []
    for _ in range(limit):
        if state in halts:
            frames.append(["halt", ["cfg", state, pack(lower), head, pack(upper)]])
            break
        written, direction, state = transitions[state, head]
        head = written
        if direction == "right":
            lower.insert(0, written)
            head = upper.pop(0) if upper else "blank"
        if direction == "left":
            upper.insert(0, written)
            head = lower.pop(0) if lower else "blank"
        frames.append(["cfg", state, pack(lower), head, pack(upper)])
    return frames

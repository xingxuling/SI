"""Candidate front end and deterministic enumeration of the free two-atom trees."""

from hashlib import sha256
import re

from .wire import canonical, digest, keys, natural, require, root, utf8

MAX_SOURCE = 16_384
MAX_LEAVES = 64
MAX_VALUES = 100_000
MAX_SHAPE_BYTES = 1_048_576
MAX_FUEL = 100_000
GRAMMAR = "hello.basis.v0-candidate"
HELLO = re.compile(r"[ \t]*Hello World[ \t]*=[ \t]*生成根[ \t]*[:：][ \t]*搜索空间爆炸[ \t]*\Z")


class ShapeParser:
    def __init__(self, line):
        self.line = line
        self.position = 0
        self.occurrence = 0
        self.byte_positions = [0]
        for c in line:
            self.byte_positions.append(self.byte_positions[-1] + len(c.encode("utf-8")))

    def space(self):
        while self.position < len(self.line) and self.line[self.position] in " \t":
            self.position += 1

    def take(self, token):
        self.space()
        found = self.line.startswith(token, self.position)
        if found:
            self.position += len(token)
        return found

    def parse(self, depth=0):
        self.space()
        require(depth < MAX_LEAVES, "INVALID_AST", "Nesting exceeds the candidate parser limit")
        start = self.position
        if self.take("("):
            left = self.parse(depth + 1)
            require(self.take(","), "INVALID_AST", "Expected ',' between child shapes")
            right = self.parse(depth + 1)
            require(self.take(")"), "INVALID_AST", "Expected ')' after child shapes")
            node = {"tag": "node", "left": left, "right": right}
        else:
            token = self.line[self.position:self.position + 1]
            require(token in ("根", "元"), "INVALID_AST", "Expected 根, 元, or a binary shape")
            self.position += 1
            node = {"tag": "atom", "role": {"根": "root", "元": "meta"}[token],
                    "occurrence": self.occurrence}
            self.occurrence += 1
        return {**node, "span": [self.byte_positions[start], self.byte_positions[self.position]]}


def source_line(raw):
    text = utf8(raw, MAX_SOURCE)
    line = text.removesuffix("\n")
    if line != text:
        line = line.removesuffix("\r")
    require("\n" not in line and "\r" not in line, "INVALID_AST", "Expected one logical source line")
    return line


def parse_source(raw):
    line = source_line(raw)
    source_root = sha256(raw).hexdigest()
    if HELLO.fullmatch(line):
        return {"format": "rl.program.v0.1-candidate", "sourceRoot": source_root,
                "entry": "hello", "grammarRef": GRAMMAR,
                "ast": {"tag": "generator-binding", "name": "Hello World",
                        "rules": ["seed.root", "seed.meta", "combine.node"]}}
    parser = ShapeParser(line)
    tree = parser.parse()
    parser.space()
    require(parser.position == len(line), "INVALID_AST", "Unexpected token after shape")
    return {"format": "rl.shape.v0.1-candidate", "sourceRoot": source_root, "ast": tree}


def make_job(raw, leaves, values=102, byte_limit=MAX_SHAPE_BYTES):
    program = parse_source(raw)
    require(program.get("entry") == "hello", "NO_INTERPRETATION", "Only Hello World is executable here")
    natural(leaves, MAX_LEAVES, "maxLeaves")
    natural(values, MAX_VALUES, "maxValues")
    natural(byte_limit, MAX_SHAPE_BYTES, "maxShapeBytes")
    require(leaves > 0, "INVALID_BOUND", "maxLeaves must be positive")
    return {"source": utf8(raw, MAX_SOURCE), "programRoot": root("program", program),
            "maxLeaves": leaves, "maxValues": values, "maxShapeBytes": byte_limit}


def checked_job(value):
    keys(value, "source programRoot maxLeaves maxValues maxShapeBytes")
    require(type(value["source"]) is str, "INVALID_RECORD", "Missing program source")
    actual = make_job(value["source"].encode("utf-8"), value["maxLeaves"],
                      value["maxValues"], value["maxShapeBytes"])
    require(value == actual, "INVALID_ROOT", "Program root does not match the source")
    return actual


def layer_sizes(leaves):
    sizes = [0, 2]
    for n in range(2, leaves + 1):
        sizes.append(sum(sizes[left] * sizes[n - left] for left in range(1, n)))
    return sizes


def shape_at(sizes, leaves, rank):
    if leaves == 1:
        return ("R", "M")[rank]
    for left in range(1, leaves):
        right = leaves - left
        count = sizes[left] * sizes[right]
        if rank < count:
            i, j = divmod(rank, sizes[right])
            return ["N", shape_at(sizes, left, i), shape_at(sizes, right, j)]
        rank -= count
    raise IndexError("Invalid tree rank")


def empty_cursor(job):
    return {"nextOrdinal": 0, "shapeBytes": 0, "prefixRoot": root("hello-prefix-initial", job)}


def append(cursor, row):
    return {"nextOrdinal": cursor["nextOrdinal"] + 1,
            "shapeBytes": cursor["shapeBytes"] + len(canonical(row["value"])),
            "prefixRoot": root("hello-prefix-step", [cursor["prefixRoot"], row])}


def checkpoint(job, cursor):
    body = {"format": "rl.checkpoint.v0.1-candidate", "job": job, "cursor": cursor}
    return {**body, "checkpointRoot": root("hello-checkpoint", body)}


def report(job, start, end, rows, fuel, status, reason):
    body = {"format": "rl.run.v0.1-candidate", "job": job, "start": start, "end": end,
            "rows": rows, "fuel": fuel, "status": status, "reason": reason,
            "authority": "NONE", "checkpoint": checkpoint(job, end)}
    return {**body, "resultRoot": root("hello-run", body)}


def value_stream(sizes, start):
    offset = 0
    for n, count in enumerate(sizes[1:], 1):
        first = max(start - offset, 0)
        for rank in range(first, count):
            yield {"leafCount": n, "ordinal": offset + rank, "value": shape_at(sizes, n, rank)}
        offset += count


def run(job, fuel, start=None):
    natural(fuel, MAX_FUEL, "fuel")
    start = empty_cursor(job) if start is None else start
    cursor = start
    rows = []
    for row in value_stream(layer_sizes(job["maxLeaves"]), start["nextOrdinal"]):
        if len(rows) == fuel:
            reason = "FUEL"
        elif cursor["nextOrdinal"] == job["maxValues"]:
            reason = "VALUE_CAP"
        else:
            new = append(cursor, row)
            if new["shapeBytes"] <= job["maxShapeBytes"]:
                rows.append(row)
                cursor = new
                continue
            reason = "SHAPE_BYTE_CAP"
        return report(job, start, cursor, rows, fuel, "PAUSED_BUDGET", reason)
    return report(job, start, cursor, rows, fuel, "COMPLETE_BOUND", "LEAF_BOUND")


def checked_cursor(cursor, job):
    keys(cursor, "nextOrdinal shapeBytes prefixRoot")
    natural(cursor["nextOrdinal"], job["maxValues"], "nextOrdinal")
    natural(cursor["shapeBytes"], job["maxShapeBytes"], "shapeBytes")
    digest(cursor["prefixRoot"])
    return cursor


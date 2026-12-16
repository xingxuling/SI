"""Independent finite checks for Hello checkpoints and positive rule packs."""

from itertools import combinations

from . import hello
from .wire import canonical, keys, natural, require


def trees(leaves):
    """Construct by shape, without the evaluator's rank/unrank algorithm."""
    if leaves == 1:
        yield "R"
        yield "M"
    else:
        for left_count in range(1, leaves):
            for left in trees(left_count):
                for right in trees(leaves - left_count):
                    yield ["N", left, right]


def rows(job):
    ordinal = 0
    for leaves in range(1, job["maxLeaves"] + 1):
        for value in trees(leaves):
            yield {"leafCount": leaves, "ordinal": ordinal, "value": value}
            ordinal += 1


def consume_prefix(job, cursor):
    """Replay the locked job's semantic prefix using only the declared ordinal."""
    hello.checked_cursor(cursor, job)
    expected = hello.empty_cursor(job)
    remainder = rows(job)
    for _ in range(cursor["nextOrdinal"]):
        item = next(remainder, None)
        require(item is not None, "INVALID_CHECKPOINT", "Prefix crosses the leaf bound")
        expected = hello.append(expected, item)
    require(expected == cursor, "INVALID_CHECKPOINT", "Checkpoint prefix does not replay")
    return remainder


def verify_checkpoint(value):
    keys(value, "format job cursor checkpointRoot", "INVALID_CHECKPOINT")
    job = hello.checked_job(value["job"])
    cursor = value["cursor"]
    consume_prefix(job, cursor)
    require(hello.checkpoint(job, cursor) == value, "INVALID_CHECKPOINT", "Invalid checkpoint root")
    return job, cursor


def verify_run(value, raw=None):
    keys(value, "format job start end rows fuel status reason authority checkpoint resultRoot")
    job = hello.checked_job(value["job"])
    if raw is not None:
        require(raw == job["source"].encode("utf-8"), "INVALID_ROOT", "Different program source")
    fuel = natural(value["fuel"], hello.MAX_FUEL, "fuel")
    start = value["start"]
    cursor = start
    expected = []
    status, reason = "COMPLETE_BOUND", "LEAF_BOUND"
    for row in consume_prefix(job, start):
        if len(expected) >= fuel:
            reason = "FUEL"
        elif cursor["nextOrdinal"] >= job["maxValues"]:
            reason = "VALUE_CAP"
        elif cursor["shapeBytes"] + len(canonical(row["value"])) > job["maxShapeBytes"]:
            reason = "SHAPE_BYTE_CAP"
        else:
            cursor = hello.append(cursor, row)
            expected.append(row)
            continue
        status = "PAUSED_BUDGET"
        break
    require(hello.report(job, start, cursor, expected, fuel, status, reason) == value,
            "INVALID_RUN", "Run differs from the independently enumerated segment")
    return {"status": "PASS", "resultRoot": value["resultRoot"],
            "checkedRows": len(expected), "prefixRoot": cursor["prefixRoot"]}


def model_intersection(domain, pack):
    """Truth-table oracle for tiny domains, independent of forward chaining."""
    require(len(domain.symbols) <= 12, "ORACLE_LIMIT", "This oracle is for tiny finite domains")
    universe = set(domain.symbols)
    intersection = set(universe)
    for size in range(len(universe) + 1):
        for candidate in combinations(sorted(universe), size):
            model = set(candidate)
            if set(pack.seed) <= model and all(
                not set(rule.needs) <= model or rule.emits in model for rule in pack.rules
            ):
                intersection &= model
    return intersection


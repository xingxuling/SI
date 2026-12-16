"""Six derived mechanisms over finite ranked domains and versioned bridges."""

from dataclasses import dataclass

from .code import finite_names
from .derive import specialize
from .wire import canonical, digest, identifier, keys, natural, require, root


def pairs(raw, check, limit):
    require(type(raw) is list and len(raw) <= limit, "INVALID_RELATION",
            "Expected a bounded finite relation")
    values = []
    for pair in raw:
        require(type(pair) is list and len(pair) == 2, "INVALID_RELATION", "Expected a pair")
        values.append((check(pair[0]), check(pair[1])))
    require(len(values) == len(set(values)), "INVALID_RELATION", "Repeated relation edge")
    return tuple(sorted(values))


def label(value):
    return natural(value, 1024, "label")


def strict_order(labels, edges):
    edges = set(edges)
    require(all(a in labels and b in labels for a, b in edges), "INVALID_ORDER",
            "Comparison references a missing label")
    for middle in labels:
        incoming = {a for a, b in edges if b == middle}
        outgoing = {b for a, b in edges if a == middle}
        edges.update((a, b) for a in incoming for b in outgoing)
    require(all(a != b for a, b in edges), "INVALID_ORDER", "Strict comparison cycle")
    return tuple(sorted(edges))


@dataclass(frozen=True)
class Order:
    objects: tuple
    labels: tuple
    lt: tuple
    ranks: tuple
    transitions: tuple
    parent_root: str | None

    @classmethod
    def parse(cls, spec, parent=None):
        keys(spec, "objects labels less rank transitions")
        objects = finite_names(spec["objects"])
        raw_labels = spec["labels"]
        require(type(raw_labels) is list and 0 < len(raw_labels) <= 128, "INVALID_ORDER",
                "Expected finite labels")
        labels = tuple(sorted(label(item) for item in raw_labels))
        require(len(labels) == len(set(labels)), "INVALID_ORDER", "Repeated label")
        lt = strict_order(labels, pairs(spec["less"], label, 16_384))
        ranks = spec["rank"]
        require(type(ranks) is dict and set(ranks) == set(objects), "INVALID_ORDER",
                "Rank must cover the object carrier exactly")
        checked_ranks = tuple(sorted((key, label(value)) for key, value in ranks.items()))
        require(all(value in labels for _, value in checked_ranks), "INVALID_ORDER",
                "Rank outside the declared order")
        transitions = pairs(spec["transitions"], identifier, 4096)
        require(all(a in objects and b in objects for a, b in transitions), "INVALID_ORDER",
                "Transition outside the object carrier")
        if parent is not None:
            digest(parent)
        return cls(objects, labels, lt, checked_ranks, transitions, parent)

    def spec(self):
        return {"objects": list(self.objects), "labels": list(self.labels),
                "less": [list(p) for p in self.lt], "rank": dict(self.ranks),
                "transitions": [list(p) for p in self.transitions]}

    @property
    def content_root(self):
        return root("order", {"parentRef": self.parent_root, **self.spec()})

    def wire(self):
        return {"orderRoot": self.content_root, "parentRef": self.parent_root, **self.spec()}


def advance(order, start, end, cover=False):
    require(type(cover) is bool, "INVALID_ORDER", "cover must be Boolean")
    require((start, end) in order.transitions, "ILLEGAL_TRANSITION", "Transition lacks a rule")
    ranks = dict(order.ranks)
    i, j = ranks[start], ranks[end]
    lt = set(order.lt)
    if i == j:
        status = "FLAT"
    elif (i, j) in lt:
        has_middle = any((i, k) in lt and (k, j) in lt for k in order.labels)
        status = "UP_NOT_COVER" if cover and has_middle else "ADVANCED"
    else:
        status = "DOWNWARD" if (j, i) in lt else "INCOMPARABLE"
    return {"orderRoot": order.content_root, "transition": [start, end], "ranks": [i, j],
            "status": status}


def regrade(old, change):
    keys(change, "labels less rank rankOnly")
    require(type(change["rankOnly"]) is bool, "INVALID_ORDER", "rankOnly must be Boolean")
    raw = old.spec()
    for name in ("labels", "less", "rank"):
        raw[name] = change[name]
    child = Order.parse(raw, old.content_root)
    fibers = {}
    ranks = dict(child.ranks)
    for x, rank in old.ranks:
        fibers.setdefault(rank, []).append(x)
    split = [xs for xs in fibers.values() if len({ranks[x] for x in xs}) > 1]
    require(not change["rankOnly"] or not split, "RANK_FIBER_SPLIT",
            f"Old label cannot distinguish {split}")
    return child, {"parentRef": old.content_root, "orderRoot": child.content_root,
                   "rankOnlyPossible": not split, "splitFibers": split}


def endpoint(value, by_root):
    require(type(value) is list and len(value) == 2, "STALE_ENDPOINT", "Expected version and fibre")
    ref, rank = digest(value[0]), label(value[1])
    require(ref in by_root and rank in by_root[ref].labels, "STALE_ENDPOINT",
            "Bridge endpoint is absent or uses a different order version")
    return ref, rank


@dataclass(frozen=True)
class Bridge:
    id: str
    source: tuple
    target: tuple
    relation: tuple

    @classmethod
    def parse(cls, value, by_root):
        keys(value, "id source target relation")
        s = endpoint(value["source"], by_root)
        t = endpoint(value["target"], by_root)
        relation = pairs(value["relation"], identifier, 4096)
        src = dict(by_root[s[0]].ranks)
        dst = dict(by_root[t[0]].ranks)
        require(all(src.get(x) == s[1] and dst.get(y) == t[1] for x, y in relation),
                "OUTSIDE_DOMAIN", "Bridge relation crosses an undeclared fibre")
        return cls(identifier(value["id"]), s, t, relation)

    def wire(self):
        return {"id": self.id, "source": list(self.source), "target": list(self.target),
                "relation": [list(p) for p in self.relation]}


def observe_inverse(bridge, target, query):
    identifier(target)
    sources = sorted(x for x, y in bridge.relation if y == target)
    require(type(query) is dict and all(x in query for x in sources), "NEEDS_EVIDENCE",
            "Query does not cover the observed fibre")
    observed = {canonical(query[x]) for x in sources}
    if len(observed) <= 1:
        return {"sources": sources, "status": "QUERY_RECOVERED" if sources else "EMPTY_FIBER",
                "value": query[sources[0]] if sources else None}
    left = sources[0]
    right = next(x for x in sources if canonical(query[x]) != canonical(query[left]))
    return {"sources": sources, "status": "COLLISION", "witness": [left, right]}


def follow(bridge, source):
    identifier(source)
    values = sorted(y for x, y in bridge.relation if x == source)
    return {"source": source, "values": values, "status": "MAPPED" if values else "OUTSIDE_DOMAIN"}


def compose(first, second, name="composite"):
    require(first.target == second.source, "STALE_ENDPOINT", "Adjacent bridge versions or fibres differ")
    destinations = {}
    for y, z in second.relation:
        destinations.setdefault(y, set()).add(z)
    joined = set()
    for x, y in first.relation:
        joined.update((x, z) for z in destinations.get(y, ()))
        require(len(joined) <= 4096, "RELATION_LIMIT", "Composite exceeds the finite relation limit")
    return Bridge(identifier(name), first.source, second.target, tuple(sorted(joined)))


@dataclass(frozen=True)
class Building:
    orders: tuple
    bridges: tuple
    parent_root: str | None = None

    @classmethod
    def make(cls, orders, bridge_records, parent=None):
        by_root = {o.content_root: o for o in orders}
        require(len(by_root) == len(orders) and 0 < len(orders) <= 32, "INVALID_ORDER",
                "Building needs distinct bounded order versions")
        require(type(bridge_records) is list and len(bridge_records) <= 64, "INVALID_RELATION",
                "Building has too many bridges")
        bridges = tuple(Bridge.parse(spec, by_root) for spec in bridge_records)
        require(len({b.id for b in bridges}) == len(bridges), "BRIDGE_CONFLICT", "Duplicate bridge id")
        if parent is not None:
            digest(parent)
        return cls(tuple(sorted(orders, key=lambda o: o.content_root)),
                   tuple(sorted(bridges, key=lambda b: b.id)), parent)

    def body(self):
        return {"parentRef": self.parent_root, "orders": [o.wire() for o in self.orders],
                "bridges": [b.wire() for b in self.bridges]}

    @property
    def content_root(self):
        return root("building", self.body())

    def path(self, names):
        require(type(names) is list and 0 < len(names) <= 64, "INVALID_RELATION", "Invalid path")
        bridges = {b.id: b for b in self.bridges}
        wanted = [identifier(name) for name in names]
        require(all(name in bridges for name in wanted), "MISSING_BRIDGE", "Path has a missing edge")
        edge, *rest = [bridges[name] for name in wanted]
        for step in rest:
            edge = compose(edge, step)
        return edge


def propose_building(parent, template, bindings):
    order_map = {o.content_root: o for o in parent.orders}
    candidate = Bridge.parse(specialize(template, bindings), order_map)
    body = {"parentRef": parent.content_root, "generatorRoot": root("building-generator", template),
            "bindings": dict(bindings), "addBridge": candidate.wire(), "rollbackRef": parent.content_root}
    return {**body, "deltaRoot": root("building-delta", body)}


def apply_building(parent, delta, template):
    keys(delta, "parentRef generatorRoot bindings addBridge rollbackRef deltaRoot")
    require(delta["parentRef"] == parent.content_root, "STALE_PARENT", "Building candidate is stale")
    require(propose_building(parent, template, delta["bindings"]) == delta, "INVALID_PATCH",
            "Building candidate fails reconstruction")
    return Building.make(parent.orders, [b.wire() for b in parent.bridges] + [delta["addBridge"]],
                         parent.content_root)


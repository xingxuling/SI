"""File-backed entry points for the two finite generation scenarios."""

from . import code, derive, order
from .wire import keys, read_json


def rules_fixture(path):
    raw = keys(read_json(path), "domain seed rules template newRule duplicate")
    domain = derive.Domain.parse(raw["domain"])
    return bundle(domain, derive.Pack.make(domain, raw["seed"], raw["rules"]))


def bundle(domain, pack):
    return {"domain": domain.wire(), "pack": pack.wire()}


def load_bundle(path):
    value = keys(read_json(path), "domain pack")
    domain = derive.Domain.parse(value["domain"])
    return domain, derive.Pack.load(value["pack"], domain)


def bridge_record(id, source, left, target, right, pairs):
    return {"id": id, "source": [source.content_root, left],
            "target": [target.content_root, right], "relation": pairs}


def order_fixture(path):
    f = keys(read_json(path), "old regrade step intermediate target query1 query2 fn editTemplate edit")
    old = order.Order.parse(f["old"])
    regraded, grade = order.regrade(old, f["regrade"])
    mid = order.Order.parse(f["intermediate"])
    target = order.Order.parse(f["target"])
    first = bridge_record("first", old, 0, mid, 0, [["a", "u"], ["b", "u"]])
    second = bridge_record("second", mid, 0, target, 0, [["u", "v"]])
    parent = order.Building.make((old, mid, target), [first, second])
    bridge = parent.path(["first"])
    function = code.Function.parse(f["fn"])
    reified = code.reify(function)
    variant = code.transform(reified, f["editTemplate"], f["edit"])
    template = bridge_record("new-bridge", old, 1, mid, 0, [[{"slot": "term"}, "u"]])
    delta = order.propose_building(parent, template, {"term": "c"})
    child = order.apply_building(parent, delta, template)
    return {"format": "rl.order-witness.v0.1-candidate", "originalOrder": old.wire(),
            "transition": order.advance(old, *f["step"]),
            "regrade": grade, "regradedOrder": regraded.wire(),
            "sameTransition": order.advance(regraded, *f["step"]),
            "bridge": bridge.wire(), "forward": [order.follow(bridge, x) for x in old.objects],
            "query1": order.observe_inverse(bridge, "u", f["query1"]),
            "query2": order.observe_inverse(bridge, "u", f["query2"]),
            "outsideProjection": sorted(set(old.objects) - {x for x, _ in bridge.relation}),
            "reified": reified, "variant": variant,
            "parent": {**parent.body(), "buildingRoot": parent.content_root},
            "child": {**child.body(), "buildingRoot": child.content_root},
            "delta": delta, "parentPath": parent.path(["first", "second"]).wire(),
            "childNewPath": child.path(["new-bridge", "second"]).wire()}


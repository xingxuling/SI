"""Guest-value codec and bounded structural checks shared by E5 and E6."""

from collections import OrderedDict

from .e4_source import MAX_ARITY, MAX_DATA_DEPTH, MAX_DATA_NODES, atom
from .wire import require

MAX_CONSTRUCTOR_ARITY = 4
MAX_TRANSITIONS = 50_000
GUARD_CACHE = 8192
NODE_TAGS = tuple(f"d{i}" for i in range(MAX_CONSTRUCTOR_ARITY + 1))


class ValueGuard:
    """Apply E4 data limits while caching metrics for immutable, shared subtrees."""

    def __init__(self):
        self.recent = OrderedDict()

    def __call__(self, data):
        self.measure(data, 0)

    def measure(self, data, level):
        require(level <= MAX_DATA_DEPTH, "DATA_LIMIT", "Outer RL value exceeds the data depth")
        if type(data) is str:
            atom(data, "INVALID_DATA")
            return 1, 0
        identity = id(data)
        cached = self.recent.get(identity)
        if cached is not None and cached[0] is data:
            self.recent.move_to_end(identity)
            size, height = cached[1:]
            require(level + height <= MAX_DATA_DEPTH, "DATA_LIMIT", "Outer RL value exceeds the data depth")
            return size, height
        require(type(data) in (list, tuple) and 0 < len(data) <= MAX_ARITY + 1,
                "INVALID_DATA", "Expected bounded tagged outer data")
        atom(data[0], "INVALID_DATA")
        size, height = 1, 0
        for child in data[1:]:
            nodes, depth = self.measure(child, level + 1)
            size += nodes
            height = max(height, depth + 1)
            require(size <= MAX_DATA_NODES, "DATA_LIMIT", "Outer RL value exceeds the data node limit")
        self.recent[identity] = (data, size, height)
        if len(self.recent) > GUARD_CACHE:
            self.recent.popitem(last=False)
        return size, height


def encode(value):
    """Give guest atoms and small tagged terms an unambiguous wire representation."""
    if type(value) is str:
        return ["d-atom", value]
    tag, *args = value  # Ordinary RL data was validated at the call boundary.
    require(len(args) <= MAX_CONSTRUCTOR_ARITY, "E5_GUEST_CONSTRUCTOR_LIMIT",
            "Guest values allow at most four constructor children")
    return [NODE_TAGS[len(args)], tag, *(encode(child) for child in args)]


def decode(value):
    require(type(value) in (list, tuple) and len(value) >= 2, "INVALID_GUEST_VALUE", "Malformed guest value")
    kind, tag, *children = value
    if kind == "d-atom":
        require(not children and type(tag) is str, "INVALID_GUEST_VALUE", "Malformed guest atom")
        return tag
    require(len(children) <= MAX_CONSTRUCTOR_ARITY and type(tag) is str
            and kind == NODE_TAGS[len(children)], "INVALID_GUEST_VALUE", "Malformed guest constructor")
    return [tag, *(decode(child) for child in children)]

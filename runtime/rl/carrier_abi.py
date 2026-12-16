"""Wire constants and foreign data functions shared by E10 and E11."""

from operator import getitem

from .carrier_values import pad, put, shape, try_field

FORMAT = "rl.e10-carrier.v0.1-candidate"
FOREIGN = {
    "zero": (0, lambda: 0),
    "inc": (1, lambda value: value + 1),
    "dec": (1, lambda value: value - 1),
    "less": (2, lambda a, b: "yes" if a < b else "no"),
    "equal": (2, lambda a, b: "yes" if a == b else "no"),
    "get": (2, getitem),
    "put": (3, put),
    "pad": (2, pad),
    "shape": (3, shape),
    "try-field": (2, try_field),
    "empty": (0, tuple),
    "prepend": (2, lambda item, items: (item, *items)),
    "tag": (2, lambda item, items: (item, *items)),
}


def is_shape(value, tag, arity):
    return type(value) is tuple and len(value) == arity + 1 and value[0] == tag

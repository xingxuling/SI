"""Generic Python data operations shared by the E9 and E10 carriers."""

from .wire import Rejected


def put(vector, index, value):
    vector[index] = value
    return vector


def pad(sequence, size):
    return [*sequence, *([None] * (size - len(sequence)))]


def shape(value, label, arity):
    return "yes" if type(value) is tuple and len(value) == arity + 1 and value[0] == label else "no"


def try_field(value, index):
    if type(value) is tuple and 1 <= index < len(value):
        return ("field-value", value[index])
    return "no-field"


def no_equation():
    raise Rejected("E9_POLICY_NO_CLAUSE", "No RL carrier equation matches")

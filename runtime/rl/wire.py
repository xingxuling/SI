"""Strict JSON, domain-separated roots, and atomic artifact output."""

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

MAX_JSON_BYTES = 8 * 1024 * 1024
SAFE_INTEGER = (1 << 53) - 1
ID = re.compile(r"[a-z][a-z0-9._-]{0,79}\Z")


class Rejected(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise Rejected(code, message)


def fail_number(_):
    raise Rejected("INVALID_JSON", "Only safe integers are supported")


def read_integer(text):
    require(len(text.lstrip("-")) <= 16, "INVALID_JSON", "Integer exceeds safe range")
    value = int(text)
    require(abs(value) <= SAFE_INTEGER, "INVALID_JSON", "Integer exceeds safe range")
    return value


def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key.isascii() and key not in result, "INVALID_JSON",
                f"Non-ASCII or duplicate JSON member: {key!r}")
        result[key] = value
    return result


def validate_wire(value):
    if type(value) is dict:
        require(all(type(k) is str and k.isascii() for k in value),
                "INVALID_JSON", "JSON member names must be ASCII")
        for item in value.values():
            validate_wire(item)
    elif type(value) in (list, tuple):
        for item in value:
            validate_wire(item)
    elif type(value) is str:
        require(all(not 0xD800 <= ord(c) <= 0xDFFF for c in value),
                "INVALID_JSON", "String contains an unpaired surrogate")
    elif type(value) is int:
        require(abs(value) <= SAFE_INTEGER, "INVALID_JSON", "Integer exceeds safe range")
    else:
        require(value is None or type(value) is bool, "INVALID_JSON", "Unsupported JSON value")


def canonical(value):
    validate_wire(value)
    return json.dumps(value, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")


def root(kind, value):
    return hashlib.sha256(f"RL/{kind}/v0.1\0".encode("ascii") + canonical(value)).hexdigest()


def utf8(raw, limit):
    require(len(raw) <= limit, "INPUT_LIMIT", "Input exceeds its byte limit")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise Rejected("INVALID_UTF8", str(error)) from error


def read_json(path):
    with Path(path).open("rb") as stream:
        data = utf8(stream.read(MAX_JSON_BYTES + 1), MAX_JSON_BYTES)
    try:
        value = json.loads(data, object_pairs_hook=object_pairs, parse_int=read_integer, parse_float=fail_number,
                           parse_constant=fail_number)
        validate_wire(value)
        return value
    except (json.JSONDecodeError, RecursionError) as error:
        raise Rejected("INVALID_JSON", str(error)) from error


def write_json(path, value):
    write_bytes(path, canonical(value) + b"\n")


def write_bytes(path, data):
    target = Path(path)
    require(len(data) <= MAX_JSON_BYTES, "OUTPUT_LIMIT", "Artifact exceeds the JSON byte limit")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".rl-", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
        os.replace(temp, target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def keys(record, fields, code="INVALID_RECORD"):
    require(type(record) is dict and set(record) == set(fields.split()), code,
            f"Expected fields: {fields}")
    return record


def natural(value, maximum, label):
    require(type(value) is int and 0 <= value <= maximum, "INVALID_BOUND",
            f"{label} must be an integer in [0, {maximum}]")
    return value


def identifier(value):
    require(type(value) is str and ID.fullmatch(value) is not None, "INVALID_IDENTIFIER",
            "Expected a lowercase ASCII identifier")
    return value


def digest(value):
    require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None,
            "INVALID_ROOT", "Expected a lowercase SHA-256 root")
    return value


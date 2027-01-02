"""Bounded, closed data contracts. Never pass validation errors to the terminal."""

import json
import math
import stat
from pathlib import Path

from jsonschema import Draft202012Validator

LIMIT = 16384
SCHEMAS = Path(__file__).parent / "schemas"


class Invalid(ValueError):
    def __init__(self):
        super().__init__("invalid incident data")


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise Invalid()
    return result


def _bad_number(_):
    raise Invalid()


def decode(blob, limit=LIMIT):
    if not isinstance(blob, bytes) or len(blob) > limit:
        raise Invalid()
    try:
        return json.loads(
            blob.decode("utf-8"), object_pairs_hook=_object, parse_constant=_bad_number
        )
    except (UnicodeError, ValueError, RecursionError):
        raise Invalid() from None


def read_json(path, limit=LIMIT):
    p = Path(path)
    if not stat.S_ISREG(p.lstat().st_mode) or p.stat().st_size > limit:
        raise Invalid()
    with p.open("rb") as handle:
        return decode(handle.read(limit + 1), limit)


def _validator(name):
    schema = read_json(SCHEMAS / name, 65536)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


INPUT = _validator("incident.json")
DECISION = _validator("decision.json")
OUTPUT = _validator("report.json")


def validate(packet):
    try:
        if len(json.dumps(packet, allow_nan=False)) > LIMIT or not INPUT.is_valid(
            packet
        ):
            raise Invalid()
        ids = set()
        for row in packet["evidence"]:
            if row["id"] in ids or not math.isfinite(row["value"]):
                raise Invalid()
            ids.add(row["id"])
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        raise Invalid() from None
    return packet


def load(path):
    return validate(read_json(path))


def require_report(report):
    if not OUTPUT.is_valid(report):
        raise Invalid()
    return report

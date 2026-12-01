"""Strict JSON: one value, one encoding, no NaN, no silent duplicate keys."""
import json
import math
from datetime import datetime, timezone


def _check(obj, where="$"):
    if obj is None or isinstance(obj, (str, bool, int)):
        return
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError(f"{where}: NaN and infinity are not allowed")
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise ValueError(f"{where}: keys must be strings, got {k!r}")
            _check(v, f"{where}.{k}")
        return
    if isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _check(v, f"{where}[{i}]")
        return
    raise ValueError(f"{where}: {type(obj).__name__} is not a JSON value")


def canonical(obj):
    """Deterministic JSON so a hash means the same thing on any machine."""
    _check(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False)


def _no_duplicates(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate JSON key {k!r}")
        out[k] = v
    return out


def _no_constant(name):
    raise ValueError(f"{name} is not allowed")


def loads(text):
    obj = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    _check(obj)  # also catches overflow such as 1e999
    return obj


def load_file(path):
    with open(path, encoding="utf-8-sig") as f:
        return loads(f.read())


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def is_utc_stamp(text):
    """True only for the exact form utc_now() writes, so stamps sort as text."""
    try:
        t = datetime.fromisoformat(text)
        if t.utcoffset() is None:
            return False
        return t.astimezone(timezone.utc).isoformat(timespec="microseconds") == text
    except (TypeError, ValueError, OverflowError):
        return False

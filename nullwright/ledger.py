"""Append-only, hash-chained ledger for forward predictions."""
import hashlib
import json
from datetime import datetime, timezone

GENESIS = "0" * 64


def _hash(seq, prev, entry):
    payload = f"{seq}|{prev}|{json.dumps(entry, sort_keys=True, separators=(',', ':'))}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append(path, entry):
    """Add one record, chaining it to the previous hash."""
    records = read(path)
    seq = len(records)
    prev = records[-1]["hash"] if records else GENESIS
    rec = {
        "seq": seq,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "entry": entry,
        "prev": prev,
        "hash": _hash(seq, prev, entry),
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []


def verify_chain(path):
    """Return (ok, index). Index is the first broken record, or None."""
    records = read(path)
    prev = GENESIS
    for i, rec in enumerate(records):
        if rec["seq"] != i or rec["prev"] != prev:
            return False, i
        if _hash(rec["seq"], rec["prev"], rec["entry"]) != rec["hash"]:
            return False, i
        prev = rec["hash"]
    return True, None

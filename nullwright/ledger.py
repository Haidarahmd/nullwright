"""Append-only, hash-chained ledger for forward predictions.

The chain detects edits, reordering and deletions in the middle. Deleting the newest
records, or rebuilding the whole chain, is only detectable against a head() you saved
somewhere the writer cannot change.
"""
import contextlib
import hashlib
import os
import time

from .canon import canonical, is_utc_stamp, loads, utc_now

GENESIS = "0" * 64
VERSION = 2
FIELDS = {"v", "seq", "recorded_at", "kind", "entry", "prev", "hash"}


class LedgerError(Exception):
    """The ledger is missing, damaged, or not safe to write to."""


def _hash(record):
    body = {k: v for k, v in record.items() if k != "hash"}
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()


@contextlib.contextmanager
def _exclusive(path, timeout=10.0):
    lockfile = f"{path}.writing"
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(lockfile, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except (FileExistsError, PermissionError):  # Windows: a delete may be pending
            if time.monotonic() >= deadline:
                raise LedgerError(f"cannot create {lockfile}: another writer holds it, or the "
                                  "folder is read-only. If no writer is running, delete it"
                                  ) from None
            time.sleep(0.01)
    try:
        yield
    finally:
        os.close(fd)
        for _ in range(100):
            try:
                os.unlink(lockfile)
                break
            except PermissionError:
                time.sleep(0.01)


def _is_blank(path):
    return not os.path.exists(path) or os.path.getsize(path) == 0


def _scan(path):
    """Return (records, bad_index). bad_index is None when the chain is intact."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return [], 0
    if not raw:
        return [], 0
    lines = raw.split(b"\n")
    torn = lines.pop() != b""  # a complete ledger ends with a newline
    records, prev, stamp = [], GENESIS, ""
    for i, line in enumerate(lines):
        try:
            rec = loads(line.decode("utf-8"))
            ok = (isinstance(rec, dict) and set(rec) == FIELDS
                  and rec["v"] == VERSION and type(rec["seq"]) is int and rec["seq"] == i
                  and rec["prev"] == prev and isinstance(rec["kind"], str)
                  and isinstance(rec["entry"], dict) and is_utc_stamp(rec["recorded_at"])
                  and rec["recorded_at"] >= stamp and _hash(rec) == rec["hash"])
        except (ValueError, TypeError, RecursionError):
            ok = False
        if not ok:
            return records, i
        records.append(rec)
        prev, stamp = rec["hash"], rec["recorded_at"]
    return records, (len(lines) if torn else None)


def extend(path, items, check=None):
    """Add several (kind, entry) records in one write and one disk flush.

    Refuses to extend a damaged ledger. check(records), if given, runs under the write
    lock and may raise to refuse the whole batch.
    """
    items = list(items)
    for kind, entry in items:
        if not isinstance(kind, str) or not isinstance(entry, dict):
            raise ValueError("kind must be text and entry must be a JSON object")
        canonical(entry)
    if not items:
        return []
    with _exclusive(path):
        records, bad = _scan(path)
        if bad is not None and not _is_blank(path):
            raise LedgerError(f"chain broken at record {bad}; refusing to append")
        if check:
            check(records)
        now = utc_now()
        if records and now < records[-1]["recorded_at"]:
            raise LedgerError("the clock is behind the last record; refusing to append")
        prev, added = records[-1]["hash"] if records else GENESIS, []
        for seq, (kind, entry) in enumerate(items, len(records)):
            rec = {"v": VERSION, "seq": seq, "recorded_at": now, "kind": kind,
                   "entry": entry, "prev": prev}
            rec["hash"] = prev = _hash(rec)
            added.append(rec)
        with open(path, "ab") as f:
            f.write("".join(canonical(r) + "\n" for r in added).encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
    return added


def append(path, entry, kind="entry", check=None):
    """Add one record. See extend()."""
    return extend(path, [(kind, entry)], check)[0]


def read(path):
    """All records of an intact ledger. Raises LedgerError otherwise."""
    if _is_blank(path):
        raise LedgerError("ledger is missing or empty")
    records, bad = _scan(path)
    if bad is not None:
        raise LedgerError(f"chain broken at record {bad}")
    return records


def head(path):
    """The value to publish: it pins every record up to now."""
    records = read(path)
    return {"count": len(records), "hash": records[-1]["hash"]}


def matches_head(records, anchor):
    """True if a saved head is a prefix of these records."""
    try:
        n = anchor["count"]
        return (type(n) is int and 1 <= n <= len(records)
                and records[n - 1]["hash"] == anchor["hash"])
    except (KeyError, TypeError):
        return False


def verify_chain(path, anchor=None):
    """Return (ok, index). Index is the first broken record, or None.

    A missing or empty ledger is not intact. With a saved anchor, truncation and
    rebuilding are detected too; the index is then where the anchor stops matching.
    """
    records, bad = _scan(path)
    if bad is not None:
        return False, bad
    if anchor is not None and not matches_head(records, anchor):
        n = anchor.get("count") if isinstance(anchor, dict) else None
        return False, min(len(records), max(n - 1, 0)) if type(n) is int else 0
    return True, None

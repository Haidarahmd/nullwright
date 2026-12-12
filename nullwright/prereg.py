"""Pre-registration: lock a protocol before results are seen.

A lock proves the protocol was not edited relative to a digest. It does not prove WHEN
the lock was made: publish the digest somewhere you do not control for that.
"""
import hashlib
import hmac
import json

from .canon import canonical, is_utc_stamp, utc_now

VERSION = 2


def digest(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def lock(protocol, path=None):
    """Freeze a protocol and return its lock record. Never overwrites a file."""
    if not isinstance(protocol, dict) or not protocol:
        raise ValueError("protocol must be a non-empty JSON object")
    record = {"v": VERSION, "harness": "nullwright", "locked_at": utc_now(),
              "protocol": json.loads(canonical(protocol))}
    record["sha256"] = digest(record)
    if path:
        text = json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False)
        with open(path, "x", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
    return record


def verify(record, expected_sha256=None, protocol=None):
    """True if the lock is self-consistent and matches whatever it is compared with.

    Without expected_sha256 this only detects careless edits: anyone can edit a protocol
    and recompute its digest. Locks made by 0.1 are checked in their legacy form.
    """
    try:
        claimed = record["sha256"]
        if "v" in record:
            if record["v"] != VERSION or not is_utc_stamp(record["locked_at"]):
                return False
            actual = digest({k: v for k, v in record.items() if k != "sha256"})
        else:
            actual = digest(record["protocol"])
        if not hmac.compare_digest(actual, claimed):
            return False
        if expected_sha256 is not None and not hmac.compare_digest(claimed, expected_sha256):
            return False
        return protocol is None or canonical(protocol) == canonical(record["protocol"])
    except (KeyError, TypeError, ValueError, AttributeError):
        return False

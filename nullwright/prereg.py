"""Pre-registration: lock a protocol before results are seen."""
import hashlib
import json
from datetime import datetime, timezone


def canonical(obj):
    """Deterministic JSON so a hash means the same thing on any machine."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def lock(protocol, path=None):
    """Freeze a protocol and return its lock record."""
    record = {
        "protocol": protocol,
        "sha256": digest(protocol),
        "locked_at": datetime.now(timezone.utc).isoformat(),
        "harness": "nullwright",
    }
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2, sort_keys=True)
    return record


def verify(lock_record):
    """True only if the protocol still hashes to the locked digest."""
    return digest(lock_record["protocol"]) == lock_record["sha256"]

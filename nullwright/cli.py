"""Command line: lock a protocol, verify it later, audit a ledger."""
import argparse
import json
import sys

from . import ledger, prereg


def main(argv=None):
    p = argparse.ArgumentParser(prog="nullwright", description="Falsify performance claims.")
    sub = p.add_subparsers(dest="cmd", required=True)

    lk = sub.add_parser("lock", help="freeze a protocol file")
    lk.add_argument("protocol")
    lk.add_argument("-o", "--out", default="protocol.lock.json")

    vf = sub.add_parser("verify", help="check a protocol against its lock")
    vf.add_argument("lockfile")

    ad = sub.add_parser("append", help="append a prediction to the ledger")
    ad.add_argument("ledger")
    ad.add_argument("entry", help="JSON object")

    au = sub.add_parser("audit", help="verify a ledger chain")
    au.add_argument("ledger")

    a = p.parse_args(argv)

    if a.cmd == "lock":
        with open(a.protocol, encoding="utf-8") as f:
            protocol = json.load(f)
        rec = prereg.lock(protocol, a.out)
        print(f"locked {a.out}: {rec['sha256']}")
        return 0

    if a.cmd == "verify":
        with open(a.lockfile, encoding="utf-8") as f:
            rec = json.load(f)
        ok = prereg.verify(rec)
        print("intact" if ok else "TAMPERED: protocol does not match its lock")
        return 0 if ok else 1

    if a.cmd == "append":
        rec = ledger.append(a.ledger, json.loads(a.entry))
        print(f"seq {rec['seq']} hash {rec['hash'][:16]}...")
        return 0

    if a.cmd == "audit":
        ok, idx = ledger.verify_chain(a.ledger)
        print("chain intact" if ok else f"chain broken at record {idx}")
        return 0 if ok else 1

    return 2


if __name__ == "__main__":
    sys.exit(main())

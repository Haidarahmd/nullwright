"""Command line. Exit codes: 0 done, 1 check failed, 2 usage or input error, 3 INVALID."""
import argparse
import json
import sys

from . import __version__, ledger, prereg, study
from .canon import load_file, loads


def _value(text):
    """JSON argument. "-" reads stdin and @file reads a file, which avoids shell quoting."""
    if text == "-":
        return loads(sys.stdin.read().lstrip("﻿"))
    return load_file(text[1:]) if text.startswith("@") else loads(text)


def _parser():
    p = argparse.ArgumentParser(prog="nullwright", description="Falsify performance claims.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("lock", help="freeze a study protocol (never overwrites)")
    c.add_argument("protocol")
    c.add_argument("-o", "--out", default="protocol.lock.json")
    c.add_argument("--freeform", action="store_true", help="lock JSON the runner cannot judge")

    c = sub.add_parser("verify", help="check a lock file")
    c.add_argument("lockfile")
    c.add_argument("--expect", metavar="SHA256", help="the digest you published")
    c.add_argument("--protocol", help="protocol file that must match the lock")

    c = sub.add_parser("start", help="open a ledger bound to a lock")
    c.add_argument("ledger")
    c.add_argument("lockfile")

    for name, what in (("predict", "record a prediction"), ("outcome", "record an outcome")):
        c = sub.add_parser(name, help=what)
        c.add_argument("ledger")
        c.add_argument("lockfile")
        c.add_argument("arm")
        c.add_argument("id")
        c.add_argument("value", help="JSON value, - for stdin, or @file")

    c = sub.add_parser("controls", help="pin the control data file in the ledger")
    c.add_argument("ledger")
    c.add_argument("lockfile")
    c.add_argument("controls")

    c = sub.add_parser("append", help="append a free-form record to a ledger without a study")
    c.add_argument("ledger")
    c.add_argument("entry", help="JSON object, - for stdin, or @file")

    c = sub.add_parser("head", help="print the ledger head, to publish")
    c.add_argument("ledger")
    c.add_argument("-o", "--out", help="also save it to a new file")

    c = sub.add_parser("audit", help="verify a ledger chain")
    c.add_argument("ledger")
    c.add_argument("--head", help="saved head file; detects truncation and rebuilding")

    c = sub.add_parser("run", help="compute the verdict")
    c.add_argument("ledger")
    c.add_argument("lockfile")
    c.add_argument("--controls")
    c.add_argument("--expect", metavar="SHA256", help="the lock digest you published")
    c.add_argument("--head", action="append", default=[], help="saved head file; repeatable")
    c.add_argument("--json", action="store_true")
    c.add_argument("--require-pass", action="store_true", help="exit 1 on FAIL, for CI")
    return p


def _dispatch(a):
    if a.cmd == "lock":
        protocol = load_file(a.protocol)
        if not a.freeform:
            study.validate(protocol)
        rec = prereg.lock(protocol, a.out)
        print(f"locked {a.out}: {rec['sha256']}")
        print("Publish this digest before any data exists. The file alone proves no date.")
        return 0

    if a.cmd == "verify":
        want = load_file(a.protocol) if a.protocol else None
        if not prereg.verify(load_file(a.lockfile), a.expect, want):
            print("TAMPERED: the lock does not match")
            return 1
        print("intact" if a.expect else
              "self-consistent (pass --expect with the published digest to detect a re-lock)")
        return 0

    if a.cmd == "start":
        rec = study.start(a.ledger, load_file(a.lockfile))
    elif a.cmd in ("predict", "outcome"):
        add = study.predict if a.cmd == "predict" else study.outcome
        rec = add(a.ledger, load_file(a.lockfile), a.arm, a.id, _value(a.value))
    elif a.cmd == "controls":
        rec = study.commit_controls(a.ledger, load_file(a.lockfile), load_file(a.controls))
    elif a.cmd == "append":
        rec = ledger.append(a.ledger, _value(a.entry))
    elif a.cmd == "head":
        h = ledger.head(a.ledger)
        if a.out:
            with open(a.out, "x", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(h) + "\n")
        print(json.dumps(h))
        return 0
    elif a.cmd == "audit":
        ok, idx = ledger.verify_chain(a.ledger, load_file(a.head) if a.head else None)
        print("chain intact" if ok else f"chain broken at record {idx}")
        return 0 if ok else 1
    else:
        v = study.run(a.ledger, load_file(a.lockfile),
                      load_file(a.controls) if a.controls else None, a.expect,
                      [load_file(h) for h in a.head])
        print(json.dumps(v.to_dict(), indent=2, sort_keys=True) if a.json else v.render())
        if v.status == "INVALID":
            return 3
        return 1 if a.require_pass and not v.passed else 0

    print(f"seq {rec['seq']} {rec['kind']} {rec['hash']}")
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            # Legacy Windows consoles keep their encoding; files and pipes get UTF-8.
            stream.reconfigure(errors="backslashreplace", **(
                {} if stream.isatty() else {"encoding": "utf-8"}))
    a = _parser().parse_args(argv)
    try:
        return _dispatch(a)
    except (OSError, ValueError, RecursionError, ledger.LedgerError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

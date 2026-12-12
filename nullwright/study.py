"""A study ties lock, ledger and nulls together and COMPUTES the verdict.

PASS and FAIL are both successful runs. INVALID means the evidence cannot support either:
a dropped loser, an undeclared arm, a swapped control file.
"""
import math

from . import ledger, nulls, prereg
from .canon import canonical
from .verdict import Verdict

SCHEMA = "nullwright/1"
REQUIRED = {"schema", "name", "hypothesis", "arms", "n", "nulls"}
DEFAULTS = {"alpha": 0.05, "direction": "greater", "min_effect": 0.0, "score": "value",
            "seed": 0, "notes": ""}
NULL_FIELDS = {"random_runs": {"runs"}, "permutation": {"n_perm", "block_size"},
               "binomial": {"p0"}}
NEEDS_CONTROLS = {"random_runs", "permutation"}


class Invalid(Exception):
    """The evidence does not satisfy the locked protocol."""


def _number(x):
    return (isinstance(x, (int, float)) and not isinstance(x, bool)
            and -1e150 <= x <= 1e150)  # False for NaN; safe for huge integers


def _count(x, low=1):
    return type(x) is int and x >= low


def _text(x):
    return isinstance(x, str) and bool(x.strip())


def validate(protocol):
    """Return the protocol with defaults filled in, or raise ValueError."""
    def need(ok, message):
        if not ok:
            raise ValueError(f"protocol: {message}")

    need(isinstance(protocol, dict), "must be a JSON object")
    missing = REQUIRED - set(protocol)
    need(not missing, f"missing {sorted(missing)}")
    unknown = set(protocol) - REQUIRED - set(DEFAULTS)
    need(not unknown, f"unknown fields {sorted(unknown)} (put free text in notes)")
    p = {**DEFAULTS, **protocol}
    need(p["schema"] == SCHEMA, f"schema must be {SCHEMA!r}")
    need(_text(p["name"]) and _text(p["hypothesis"]), "name and hypothesis must be text")
    need(isinstance(p["notes"], str), "notes must be text")
    need(isinstance(p["arms"], list) and p["arms"] and all(_text(a) for a in p["arms"])
         and len(set(p["arms"])) == len(p["arms"]), "arms must be a list of unique names")
    need(_count(p["n"], 2), "n must be an integer >= 2 (observations per arm)")
    need(_number(p["alpha"]) and 0 < p["alpha"] <= 0.5, "alpha must be in (0, 0.5]")
    need(p["direction"] in ("greater", "less"), "direction must be greater or less")
    need(p["score"] in ("value", "signed", "hit"), "score must be value, signed or hit")
    need(_number(p["min_effect"]) and p["min_effect"] >= 0, "min_effect must be >= 0")
    need(_count(p["seed"], 0), "seed must be an integer >= 0")
    need(isinstance(p["nulls"], list) and p["nulls"], "nulls must be a non-empty list")
    names = set()
    for t in p["nulls"]:
        need(isinstance(t, dict) and _text(t.get("name")), "each null needs a name")
        method = t.get("method")
        need(isinstance(method, str) and method in NULL_FIELDS,
             f"null method must be one of {sorted(NULL_FIELDS)}")
        need(t["name"] not in names, f"duplicate null {t['name']!r}")
        names.add(t["name"])
        need(set(t) == {"name", "method"} | NULL_FIELDS[method],
             f"null {t['name']!r} needs exactly name, method, {sorted(NULL_FIELDS[method])}")
        if method == "binomial":
            need(_number(t["p0"]) and 0 < t["p0"] < 1, "p0 must be between 0 and 1")
            rate = t["p0"] if p["direction"] == "greater" else 1 - t["p0"]
            floor = rate ** p["n"]
        elif method == "random_runs":
            need(_count(t["runs"]), "runs must be a positive integer")
            floor = 1 / (t["runs"] + 1)
        else:
            need(_count(t["n_perm"]) and _count(t["block_size"]),
                 "n_perm and block_size must be positive integers")
            need(p["n"] % t["block_size"] == 0, "n must be a multiple of block_size")
            k = p["n"] // t["block_size"]
            floor = 1 / (t["n_perm"] + 1)
            # Also limited by how many ways the labels can be arranged. 60 is far past it.
            if k < 60:
                floor = max(floor, 1 / math.comb(2 * k, k))
        need(floor * len(p["arms"]) <= p["alpha"],
             f"null {t['name']!r} can never reach alpha after correction for "
             f"{len(p['arms'])} arm(s); increase n or the number of runs")
    return p


def _needs_controls(p):
    return any(t["method"] in NEEDS_CONTROLS for t in p["nulls"])


def start(path, lock_record):
    """Open a new ledger bound to one lock."""
    if not prereg.verify(lock_record) or lock_record.get("v") != prereg.VERSION:
        raise ValueError("the lock does not verify")
    validate(lock_record["protocol"])

    def check(records):
        if records:
            raise ValueError("this ledger has already been started")

    return ledger.append(path, {"lock_sha256": lock_record["sha256"]}, "start", check)


def _bound(records, lock_record):
    if not prereg.verify(lock_record) or lock_record.get("v") != prereg.VERSION:
        raise ValueError("the lock does not verify")
    if not records or records[0]["kind"] != "start" or records[0]["entry"] != {
            "lock_sha256": lock_record["sha256"]}:
        raise ValueError("this ledger was not started with this lock")
    return validate(lock_record["protocol"])


def _tally(records, p):
    """Replay the ledger. Raises Invalid on anything the protocol does not allow."""
    preds = {a: {} for a in p["arms"]}
    outs = {a: {} for a in p["arms"]}
    controls, early = None, None
    for r in records[1:]:
        e, kind, at = r["entry"], r["kind"], f"record {r['seq']}"
        if kind == "controls":
            if controls is not None:
                raise Invalid(f"{at}: controls were committed twice")
            if set(e) != {"sha256"} or not isinstance(e["sha256"], str):
                raise Invalid(f"{at}: malformed controls record")
            controls, early = e["sha256"], not any(outs.values())
            continue
        if kind not in ("prediction", "outcome"):
            raise Invalid(f"{at}: unexpected kind {kind!r}")
        if set(e) != {"arm", "id", "value"} or not _text(e["id"]):
            raise Invalid(f"{at}: needs exactly arm, id and value")
        if not isinstance(e["arm"], str) or e["arm"] not in preds:
            raise Invalid(f"{at}: arm {e['arm']!r} is not in the protocol")
        arm, i = e["arm"], e["id"]
        if kind == "prediction":
            if i in preds[arm]:
                raise Invalid(f"{at}: {arm}/{i} was predicted twice")
            if len(preds[arm]) == p["n"]:
                raise Invalid(f"{at}: arm {arm!r} already has its {p['n']} predictions")
            if p["score"] == "signed" and (not _number(e["value"])
                                           or e["value"] not in (-1, 1)):
                raise Invalid(f"{at}: a signed prediction must be -1 or 1")
            preds[arm][i] = e["value"]
        else:
            if i not in preds[arm]:
                raise Invalid(f"{at}: outcome {arm}/{i} has no earlier prediction")
            if i in outs[arm]:
                raise Invalid(f"{at}: {arm}/{i} has two outcomes")
            if p["score"] != "hit" and not _number(e["value"]):
                raise Invalid(f"{at}: the outcome must be a number")
            outs[arm][i] = e["value"]
    return preds, outs, controls, early


def record_many(path, lock_record, items):
    """Add (kind, entry) records the protocol allows, all or none, with one disk flush."""
    items = list(items)

    def check(records):
        p = _bound(records, lock_record)
        trial = [{"seq": len(records) + i, "kind": k, "entry": e}
                 for i, (k, e) in enumerate(items)]
        try:
            _tally(records + trial, p)
        except Invalid as err:
            raise ValueError(str(err)) from None

    return ledger.extend(path, items, check)


def record(path, lock_record, kind, entry):
    """Add one prediction, outcome or controls commitment, if the protocol allows it."""
    return record_many(path, lock_record, [(kind, entry)])[0]


def predict(path, lock_record, arm, id, value):
    return record(path, lock_record, "prediction", {"arm": arm, "id": id, "value": value})


def outcome(path, lock_record, arm, id, value):
    return record(path, lock_record, "outcome", {"arm": arm, "id": id, "value": value})


def commit_controls(path, lock_record, controls):
    """Pin the control data. Do it before the first outcome: the report says if you did."""
    return record(path, lock_record, "controls", {"sha256": prereg.digest(controls)})


def _score(p, prediction, result):
    if p["score"] == "signed":
        return float(prediction * result)
    if p["score"] == "hit":
        return float(canonical(prediction) == canonical(result))
    return float(result)


def _control(controls, test, arm):
    try:
        return controls[test["name"]][arm]
    except (KeyError, TypeError):
        raise Invalid(f"controls: nothing for {test['name']!r} / {arm!r}") from None


def _numbers(values, n, where):
    if not isinstance(values, list) or len(values) != n or not all(map(_number, values)):
        raise Invalid(f"{where}: expected a list of {n} numbers")
    return values


def _test(p, test, arm, scores, controls):
    """Return one null's p-value, effect and details. Positive effect favours the claim."""
    sign = 1.0 if p["direction"] == "greater" else -1.0
    n, where = p["n"], f"controls {test['name']!r} / {arm!r}"
    mean = math.fsum(scores) / n
    if test["method"] == "binomial":
        if any(s not in (0.0, 1.0) for s in scores):
            raise Invalid("a binomial null needs scores of 0 or 1")
        k = int(sum(scores))
        return {"p": nulls.binomial_tail(k, n, test["p0"], p["direction"]),
                "effect": sign * (mean - test["p0"]), "detail": f"{k}/{n} vs {test['p0']}"}
    raw = _control(controls, test, arm)
    if test["method"] == "random_runs":
        if not isinstance(raw, list) or len(raw) != test["runs"]:
            raise Invalid(f"{where}: expected {test['runs']} runs")
        rows = [_numbers(r, n, f"{where} run {i}") for i, r in enumerate(raw)]
        runs = [sign * m for m in nulls.run_metrics(rows, n)]
        return {"p": nulls.placebo_p(sign * mean, runs),
                "effect": sign * mean - math.fsum(runs) / len(runs),
                "detail": f"luck percentile {nulls.luck_percentile(sign * mean, runs):.1f}"
                          f" of {len(runs)} runs"}
    ctrl = _numbers(raw, n, where)
    return {"p": nulls.permutation_test(scores, ctrl, test["n_perm"], p["seed"],
                                        p["direction"], test["block_size"]),
            "effect": sign * (mean - math.fsum(ctrl) / n),
            "detail": f"{test['n_perm']} permutations, block {test['block_size']}"}


def run(path, lock_record, controls=None, expected_lock=None, anchors=()):
    """Compute the verdict. Never raises for bad evidence: that is an INVALID verdict."""
    proto = lock_record.get("protocol") if isinstance(lock_record, dict) else None
    name = proto.get("name") if isinstance(proto, dict) else None
    name = name if _text(name) else "unnamed study"
    prov = {"computed_by": "nullwright", "lock_sha256": None, "locked_at": None}
    try:
        if not prereg.verify(lock_record) or lock_record.get("v") != prereg.VERSION:
            raise Invalid("the lock does not verify")
        prov["lock_sha256"] = lock_record["sha256"]
        prov["locked_at"] = lock_record["locked_at"]
        if expected_lock is not None and not prereg.verify(lock_record, expected_lock):
            raise Invalid("the lock is not the one that was published")
        records = ledger.read(path)
        prov["ledger_records"] = len(records)
        prov["ledger_head"] = records[-1]["hash"]
        for i, a in enumerate(anchors):
            if not ledger.matches_head(records, a):
                raise Invalid(f"saved head {i + 1} does not match this ledger")
        p = _bound(records, lock_record)
        if lock_record["locked_at"] > records[0]["recorded_at"]:
            raise Invalid("the ledger was started before the lock")
        preds, outs, pinned, early = _tally(records, p)
        for arm in p["arms"]:
            if len(preds[arm]) != p["n"] or len(outs[arm]) != p["n"]:
                raise Invalid(f"arm {arm!r} has {len(preds[arm])} predictions and "
                              f"{len(outs[arm])} outcomes; the protocol requires {p['n']}")
        if _needs_controls(p):
            if controls is None:
                raise Invalid("this protocol needs a controls file")
            if pinned is None:
                raise Invalid("the controls were never committed to the ledger")
            if prereg.digest(controls) != pinned:
                raise Invalid("the controls are not the ones committed to the ledger")
            prov["controls_sha256"] = pinned
            prov["controls_committed_before_first_outcome"] = early
        arms = {}
        for arm in p["arms"]:
            scores = [_score(p, preds[arm][i], outs[arm][i]) for i in preds[arm]]
            tests = {t["name"]: _test(p, t, arm, scores, controls) for t in p["nulls"]}
            arms[arm] = {"n": p["n"], "mean": math.fsum(scores) / p["n"], "tests": tests,
                         # Every null must reject, so an arm is as good as its worst one.
                         "p": max(t["p"] for t in tests.values()),
                         "effect": min(t["effect"] for t in tests.values())}
        for a, adj in zip(arms.values(), nulls.holm_bonferroni([a["p"] for a in arms.values()])):
            a["p_adjusted"] = adj
            a["passed"] = bool(adj <= p["alpha"] and a["effect"] > 0
                               and a["effect"] >= p["min_effect"])
    except (Invalid, ledger.LedgerError, ValueError, TypeError, OverflowError, OSError) as err:
        return Verdict(name=name, passed=False, status="INVALID", notes=str(err),
                       provenance=prov)
    prov["lock_matched_expected_digest"] = expected_lock is not None
    prov["saved_heads_checked"] = len(anchors)
    passed = any(a["passed"] for a in arms.values())
    return Verdict(name=name, passed=passed, status="PASS" if passed else "FAIL", arms=arms,
                   metrics={"hypothesis": p["hypothesis"], "direction": p["direction"],
                            "alpha (after Holm across arms)": p["alpha"],
                            "min_effect": p["min_effect"], "score": p["score"],
                            "seed": p["seed"]},
                   notes=p["notes"], provenance=prov)

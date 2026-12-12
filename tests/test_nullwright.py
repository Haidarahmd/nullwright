import json

import numpy as np
import pytest

from nullwright import ledger, nulls, prereg
from nullwright.verdict import Verdict


def test_canonical_is_order_independent():
    assert prereg.canonical({"a": 1, "b": 2}) == prereg.canonical({"b": 2, "a": 1})


def test_lock_and_verify_roundtrip(tmp_path):
    protocol = {"hypothesis": "beats luck", "n_days": 100}
    path = tmp_path / "lock.json"
    rec = prereg.lock(protocol, path)
    assert prereg.verify(json.loads(path.read_text())) is True
    body = {k: v for k, v in rec.items() if k != "sha256"}
    assert rec["sha256"] == prereg.digest(body)  # 0.2: the digest covers locked_at too


def test_tampered_protocol_fails_verification():
    rec = prereg.lock({"hypothesis": "beats luck", "n_days": 100})
    rec["protocol"]["n_days"] = 30
    assert prereg.verify(rec) is False


def test_ledger_chains(tmp_path):
    p = tmp_path / "l.jsonl"
    a = ledger.append(p, {"pred": 1})
    b = ledger.append(p, {"pred": 2})
    assert a["prev"] == ledger.GENESIS
    assert b["prev"] == a["hash"]
    assert ledger.verify_chain(p) == (True, None)


def test_ledger_detects_edit(tmp_path):
    p = tmp_path / "l.jsonl"
    ledger.append(p, {"pred": 1})
    ledger.append(p, {"pred": 2})
    lines = p.read_text().splitlines()
    rec = json.loads(lines[0])
    rec["entry"]["pred"] = 999
    lines[0] = json.dumps(rec, sort_keys=True)
    p.write_text("\n".join(lines) + "\n")
    ok, idx = ledger.verify_chain(p)
    assert ok is False and idx == 0


def test_ledger_detects_deletion(tmp_path):
    p = tmp_path / "l.jsonl"
    for i in range(3):
        ledger.append(p, {"pred": i})
    lines = p.read_text().splitlines()
    p.write_text("\n".join([lines[0], lines[2]]) + "\n")
    ok, idx = ledger.verify_chain(p)
    assert ok is False and idx == 1


def test_permutation_p_is_small_for_real_effect():
    rng = np.random.default_rng(1)
    a = rng.normal(1.0, 0.1, 100)
    b = rng.normal(0.0, 0.1, 100)
    p = nulls.permutation_test(a, b, n_perm=500, seed=7)
    assert 0.0 < p <= 0.05


def test_permutation_p_is_large_for_no_effect():
    rng = np.random.default_rng(2)
    a = rng.normal(0.0, 1.0, 100)
    b = rng.normal(0.0, 1.0, 100)
    p = nulls.permutation_test(a, b, n_perm=500, seed=7)
    assert p > 0.05


def test_placebo_p_bounds():
    assert nulls.placebo_p(1.0, []) == 1.0
    assert nulls.placebo_p(5.0, [1.0, 2.0]) == pytest.approx(1 / 3)
    assert nulls.placebo_p(0.0, [1.0, 2.0]) == pytest.approx(1.0)


def test_luck_percentile():
    assert nulls.luck_percentile(5.0, [1, 2, 3, 4]) == 100.0
    assert nulls.luck_percentile(0.0, [1, 2, 3, 4]) == 0.0


def test_verdict_renders_outcome():
    v = Verdict(name="apex-100d", passed=False, metrics={"trades": 559}, notes="no edge")
    text = v.render()
    assert "FAIL" in text and "559" in text and "no edge" in text

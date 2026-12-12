"""Regressions for the 0.1 review, plus the command line."""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from nullwright import canon, ledger, nulls, prereg, study
from nullwright.cli import main

ROOT = Path(__file__).resolve().parent.parent
NAN = float("nan")


# --- nulls -------------------------------------------------------------------------

def test_a_losing_system_does_not_look_significant():
    rng = np.random.default_rng(0)
    a, b = rng.normal(-1, 1, 200), rng.normal(0, 1, 200)
    assert nulls.permutation_test(a, b, 199) > 0.95
    assert nulls.permutation_test(a, b, 199, alternative="less") < 0.05
    assert nulls.permutation_test(a, b, 199, alternative="two-sided") < 0.05


@pytest.mark.parametrize("bad", [[NAN, 1], [float("inf"), 1], ["1", "2"], [None, 1],
                                 [[1, 2]], [1e200, 1]])
def test_bad_numbers_raise_instead_of_passing(bad):
    for call in (lambda: nulls.permutation_test(bad, [1, 2], 9),
                 lambda: nulls.permutation_test([1, 2], bad, 9),
                 lambda: nulls.placebo_p(1.0, bad),
                 lambda: nulls.luck_percentile(1.0, bad)):
        with pytest.raises(ValueError):
            call()


def test_nan_observed_raises():
    for f in (nulls.placebo_p, nulls.luck_percentile):
        with pytest.raises(ValueError):
            f(NAN, [1.0, 2.0])


@pytest.mark.parametrize("kw", [{"n_perm": 0}, {"n_perm": -1}, {"n_perm": True},
                                {"block_size": 0}, {"block_size": 2}, {"alternative": "x"}])
def test_permutation_rejects_bad_settings(kw):
    with pytest.raises(ValueError):
        nulls.permutation_test([1, 2, 3], [1, 2, 3], **{"n_perm": 9, **kw})


def test_identical_data_gives_p_of_one():
    assert nulls.permutation_test([0.1] * 30, [0.1] * 30, 99) == 1.0


def test_block_permutation_is_more_cautious_on_correlated_data():
    rng = np.random.default_rng(4)
    a = np.repeat(rng.normal(0.8, 1, 10), 20)
    b = np.repeat(rng.normal(0, 1, 10), 20)
    plain = nulls.permutation_test(a, b, 999)
    assert nulls.permutation_test(a, b, 999, block_size=20) > plain


def test_holm_known_values_and_bounds():
    assert nulls.holm_bonferroni([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert nulls.holm_bonferroni([]) == []
    for bad in ([NAN], [-0.1], [1.1]):
        with pytest.raises(ValueError):
            nulls.holm_bonferroni(bad)


def test_binomial_known_values():
    assert nulls.binomial_tail(0, 3000, 0.001) == pytest.approx(0.999 ** 3000, rel=1e-6)
    assert nulls.binomial_tail(8, 10, 0.5, "greater") == pytest.approx(56 / 1024)
    assert nulls.binomial_tail(90, 3000, 0.001, "greater") < 1e-9


@pytest.mark.parametrize("k,n,p", [(11, 10, 0.5), (-1, 10, 0.5), (1.5, 10, 0.5), (0, 0, 0.5),
                                   (1, 10, 0), (1, 10, 1), (1, 10, NAN), (True, 10, 0.5)])
def test_binomial_rejects_impossible_input(k, n, p):
    for alt in nulls.ALTERNATIVES:
        with pytest.raises(ValueError):
            nulls.binomial_tail(k, n, p, alt)


# --- lock --------------------------------------------------------------------------

def test_lock_time_is_covered_by_the_digest():
    rec = prereg.lock({"a": 1})
    assert prereg.verify({**rec, "locked_at": "2020-01-01T00:00:00.000000+00:00"}) is False


def test_lock_never_overwrites(tmp_path):
    prereg.lock({"a": 1}, tmp_path / "x")
    with pytest.raises(FileExistsError):
        prereg.lock({"a": 2}, tmp_path / "x")
    assert json.loads((tmp_path / "x").read_text())["protocol"] == {"a": 1}


def test_lock_is_not_changed_by_later_edits_to_the_object():
    p = {"a": [1]}
    rec = prereg.lock(p)
    p["a"].append(2)
    assert prereg.verify(rec)


def test_expected_digest_catches_a_recomputed_lock():
    old, new = prereg.lock({"a": 1}), prereg.lock({"a": 2})
    assert prereg.verify(new) and not prereg.verify(new, old["sha256"])
    assert prereg.verify(old, old["sha256"], {"a": 1}) and not prereg.verify(old, None, {"a": 2})


def test_legacy_lock_verifies_but_cannot_start_a_study(tmp_path):
    old = {"protocol": {"a": 1}, "sha256": prereg.digest({"a": 1}), "locked_at": "x"}
    assert prereg.verify(old)
    with pytest.raises(ValueError):
        study.start(tmp_path / "l", old)


@pytest.mark.parametrize("bad", [None, {}, [], "x", {"sha256": None, "protocol": {}},
                                 {"v": 9, "sha256": "x"}])
def test_verify_returns_false_on_garbage(bad):
    assert prereg.verify(bad) is False


@pytest.mark.parametrize("bad", [{}, [], None, {"a": NAN}, {1: 2}, {"a": {1}}])
def test_lock_rejects_bad_protocols(bad):
    with pytest.raises(ValueError):
        prereg.lock(bad)


@pytest.mark.parametrize("text", ['{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}', '{"a":1e999}'])
def test_strict_json(text):
    with pytest.raises(ValueError):
        canon.loads(text)


# --- ledger ------------------------------------------------------------------------

@pytest.fixture
def chain(tmp_path):
    p = tmp_path / "l.jsonl"
    for i in range(4):
        ledger.append(p, {"i": i, "t": "naïve €"})
    return p


def edit(path, i, **kw):
    rows = path.read_bytes().splitlines(keepends=True)
    rows[i] = (canon.canonical({**json.loads(rows[i]), **kw}) + "\n").encode()
    path.write_bytes(b"".join(rows))


@pytest.mark.parametrize("kw", [{"recorded_at": "1999-01-01T00:00:00.000000+00:00"},
                                {"kind": "x"}, {"seq": 7}, {"v": 1}, {"entry": {}},
                                {"entry": []}, {"hash": "0"}, {"hash": None}, {"extra": 1},
                                {"seq": True}, {"recorded_at": 5}])
def test_every_field_is_protected(chain, kw):
    edit(chain, 1, **kw)
    assert ledger.verify_chain(chain) == (False, 1)


def test_saved_head_detects_truncation_and_rebuilding(chain, tmp_path):
    h = ledger.head(chain)
    rows = chain.read_bytes().splitlines(keepends=True)
    ledger.append(chain, {"i": 4})
    assert ledger.verify_chain(chain, h) == (True, None)  # growing is fine
    chain.write_bytes(b"".join(rows[:2]))
    assert ledger.verify_chain(chain) == (True, None)     # invisible without the head
    assert ledger.verify_chain(chain, h) == (False, 2)
    other = tmp_path / "other"
    for i in range(4):
        ledger.append(other, {"i": i})
    assert ledger.verify_chain(other, h)[0] is False


@pytest.mark.parametrize("bad", [{}, [], "x", {"count": True, "hash": "x"},
                                 {"count": 0, "hash": "x"}, {"count": -5, "hash": "x"}])
def test_bad_heads_do_not_verify(chain, bad):
    assert ledger.verify_chain(chain, bad)[0] is False


def test_missing_and_empty_are_not_intact(tmp_path):
    p = tmp_path / "x"
    assert ledger.verify_chain(p) == (False, 0)
    p.write_bytes(b"")
    assert ledger.verify_chain(p) == (False, 0)
    ledger.append(p, {"a": 1})
    assert ledger.verify_chain(p) == (True, None)


@pytest.mark.parametrize("tail", [b"{", b"{}\n", b"\n", b"\xff\xfe\n", b"[" * 100000 + b"\n"],
                         ids=["torn", "wrong", "blank", "binary", "deep"])
def test_damage_is_reported_and_never_extended(chain, tail):
    with open(chain, "ab") as f:
        f.write(tail)
    before = chain.read_bytes()
    assert ledger.verify_chain(chain) == (False, 4)
    with pytest.raises(ledger.LedgerError):
        ledger.append(chain, {"i": 5})
    assert chain.read_bytes() == before


def test_missing_final_newline_is_damage(chain):
    chain.write_bytes(chain.read_bytes()[:-1])
    assert ledger.verify_chain(chain)[0] is False


def test_windows_line_endings_survive(chain):
    chain.write_bytes(chain.read_bytes().replace(b"\n", b"\r\n"))
    assert ledger.verify_chain(chain) == (True, None)


def test_clock_going_backwards_is_refused(chain, monkeypatch):
    monkeypatch.setattr(ledger, "utc_now", lambda: "1999-01-01T00:00:00.000000+00:00")
    with pytest.raises(ledger.LedgerError, match="clock"):
        ledger.append(chain, {})


@pytest.mark.parametrize("bad", [[], 1, None, {"a": NAN}])
def test_entries_are_validated_before_writing(tmp_path, bad):
    with pytest.raises(ValueError):
        ledger.append(tmp_path / "x", bad)
    assert not (tmp_path / "x").exists()


def test_a_batch_is_all_or_nothing(chain):
    before = chain.read_bytes()
    with pytest.raises(ValueError):
        ledger.extend(chain, [("a", {}), ("b", {"x": NAN})])
    assert chain.read_bytes() == before and ledger.extend(chain, []) == []
    assert [r["seq"] for r in ledger.extend(chain, [("a", {}), ("b", {})])] == [4, 5]
    assert ledger.verify_chain(chain) == (True, None)


def test_concurrent_writers_do_not_fork_the_chain(tmp_path):
    p = tmp_path / "l"
    code = ("import sys; from nullwright import ledger\n"
            "for i in range(15): ledger.append(sys.argv[1], {'i': i})")
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    procs = [subprocess.Popen([sys.executable, "-c", code, str(p)], env=env) for _ in range(4)]
    assert [x.wait(60) for x in procs] == [0] * 4
    assert ledger.verify_chain(p) == (True, None) and len(ledger.read(p)) == 60
    assert not (tmp_path / "l.writing").exists()


# --- command line ------------------------------------------------------------------

def cli(*args, stdin=None):
    return subprocess.run([sys.executable, "-m", "nullwright", *map(str, args)], text=True,
                          input=stdin, capture_output=True, cwd=ROOT, encoding="utf-8")


def test_python_dash_m_works():
    assert cli("--version").stdout.strip() == "0.2.0"


def test_cli_full_study(tmp_path, capsys):
    proto, lock, led, head = (tmp_path / n for n in ("p.json", "l.json", "led", "head"))
    proto.write_text(json.dumps({
        "schema": study.SCHEMA, "name": "<b>|é", "hypothesis": "calls direction",
        "arms": ["m"], "n": 6, "score": "hit",
        "nulls": [{"name": "coin", "method": "binomial", "p0": 0.5}]}), encoding="utf-8")
    assert main(["lock", str(proto), "-o", str(lock)]) == 0
    assert main(["lock", str(proto), "-o", str(lock)]) == 2
    sha = json.loads(lock.read_text(encoding="utf-8"))["sha256"]
    assert main(["verify", str(lock), "--expect", sha, "--protocol", str(proto)]) == 0
    assert main(["verify", str(lock), "--expect", "0" * 64]) == 1
    assert main(["start", str(led), str(lock)]) == 0
    assert main(["start", str(led), str(lock)]) == 2
    assert main(["run", str(led), str(lock)]) == 3
    for i in range(6):
        assert main(["predict", str(led), str(lock), "m", str(i), '"up"']) == 0
        assert main(["outcome", str(led), str(lock), "m", str(i), '"up"']) == 0
    assert main(["head", str(led), "-o", str(head)]) == 0
    assert main(["audit", str(led), "--head", str(head)]) == 0
    capsys.readouterr()
    assert main(["run", str(led), str(lock), "--expect", sha, "--head", str(head),
                 "--require-pass"]) == 0
    out = capsys.readouterr().out
    assert "PASS" in out and "Computed from the lock and the ledger" in out
    assert "&lt;b>\\|" in out and "0.0156" in out
    assert main(["run", str(led), str(lock), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "PASS"


def test_fail_is_a_successful_run(tmp_path):
    lock = prereg.lock({"schema": study.SCHEMA, "name": "x", "hypothesis": "h", "arms": ["m"],
                        "n": 5, "score": "hit",
                        "nulls": [{"name": "c", "method": "binomial", "p0": 0.5}]},
                       tmp_path / "k")
    study.start(tmp_path / "l", lock)
    for i in range(5):
        study.predict(tmp_path / "l", lock, "m", str(i), 1)
        study.outcome(tmp_path / "l", lock, "m", str(i), 0)
    args = ["run", str(tmp_path / "l"), str(tmp_path / "k")]
    assert main(args) == 0 and main(args + ["--require-pass"]) == 1


def test_stdin_and_files_avoid_shell_quoting(tmp_path):
    f = tmp_path / "e.json"
    f.write_bytes(b'\xef\xbb\xbf{"a": 1}')  # PowerShell writes a byte-order mark
    assert cli("append", tmp_path / "l", "-", stdin='{"a": 1}').returncode == 0
    assert cli("append", tmp_path / "l", f"@{f}").returncode == 0
    assert cli("audit", tmp_path / "l").stdout.strip() == "chain intact"


@pytest.mark.parametrize("args", [["append", "L", "{"], ["append", "L", "[]"],
                                  ["verify", "missing"], ["head", "missing"],
                                  ["lock", "missing"], ["run", "L", "missing"]])
def test_input_errors_are_messages_not_tracebacks(tmp_path, args):
    r = cli(*[str(tmp_path / a) if a in ("L", "missing") else a for a in args])
    assert r.returncode == 2 and r.stderr.startswith("error:")


def test_demo_runs():
    r = subprocess.run([sys.executable, "examples/demo_end_to_end.py"], cwd=ROOT, text=True,
                       capture_output=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert "coin-flip: FAIL" in r.stdout and "real-edge: PASS" in r.stdout
    assert "losing: FAIL" in r.stdout and "dropped-loser: INVALID" in r.stdout


# --- added after mutation testing showed these were not covered ---------------------

@pytest.mark.parametrize("field,value", [("prev", "0" * 64), ("seq", 9)])
def test_a_link_with_a_recomputed_hash_is_still_broken(chain, field, value):
    rows = [json.loads(x) for x in chain.read_bytes().splitlines()]
    rows[3][field] = value
    rows[3]["hash"] = ledger._hash(rows[3])
    chain.write_bytes(b"".join((canon.canonical(r) + "\n").encode() for r in rows))
    assert ledger.verify_chain(chain) == (False, 3)


def test_run_metrics_checks_every_length():
    assert nulls.run_metrics([[1, 2], [3, 5]], 2) == [1.5, 4.0]
    with pytest.raises(ValueError):
        nulls.run_metrics([[1, 2], [3]], 2)


def test_blocks_stay_together():
    # Two blocks per group gives only 6 arrangements, so p cannot go far below 1/6.
    a, b = [10.0] * 20, [0.0] * 20
    assert nulls.permutation_test(a, b, 1999, block_size=10) == pytest.approx(1 / 6, abs=0.04)
    assert nulls.permutation_test(a, b, 1999) < 0.01

"""The runner: what may pass, and every way of cheating that must not."""
import copy
import json

import numpy as np
import pytest

from nullwright import ledger, prereg, study
from nullwright.verdict import Verdict

N = 20


def proto(**kw):
    p = {"schema": study.SCHEMA, "name": "t", "hypothesis": "beats random", "arms": ["main"],
         "n": N, "nulls": [{"name": "placebo", "method": "random_runs", "runs": 99},
                           {"name": "labels", "method": "permutation", "n_perm": 199,
                            "block_size": 1}]}
    p.update(kw)
    return p


def noise(p, seed=0):
    rng, out = np.random.default_rng(seed), {}
    for t in p["nulls"]:
        shape = {"random_runs": (t.get("runs"), p["n"]), "permutation": (p["n"],)}
        if t["method"] in shape:
            out[t["name"]] = {a: rng.normal(0, 1, shape[t["method"]]).tolist()
                              for a in p["arms"]}
    return out


class Study:
    def __init__(self, tmp_path, p, means, commit="before"):
        self.path, self.lock = tmp_path / "l.jsonl", prereg.lock(p)
        self.controls = noise(p)
        study.start(self.path, self.lock)
        if commit == "before":
            study.commit_controls(self.path, self.lock, self.controls)
        rng = np.random.default_rng(1)
        for arm, mean in means.items():
            for i, x in enumerate(rng.normal(mean, 1, p["n"])):
                study.predict(self.path, self.lock, arm, str(i), 1)
                study.outcome(self.path, self.lock, arm, str(i), float(x))
        if commit == "after":
            study.commit_controls(self.path, self.lock, self.controls)

    def run(self, **kw):
        return study.run(self.path, self.lock, kw.pop("controls", self.controls), **kw)


def test_strong_system_passes(tmp_path):
    v = Study(tmp_path, proto(), {"main": 3}).run()
    assert v.status == "PASS" and v.passed is True
    assert v.provenance["controls_committed_before_first_outcome"] is True


@pytest.mark.parametrize("mean", [0, -3])
def test_lucky_and_losing_systems_fail(tmp_path, mean):
    assert Study(tmp_path, proto(), {"main": mean}).run().status == "FAIL"


def test_direction_less_reverses_the_claim(tmp_path):
    s = Study(tmp_path, proto(direction="less"), {"main": -3})
    assert s.run().status == "PASS"


def test_direction_less_fails_a_high_score(tmp_path):
    assert Study(tmp_path, proto(direction="less"), {"main": 3}).run().status == "FAIL"


def test_min_effect_blocks_a_small_but_significant_result(tmp_path):
    assert Study(tmp_path, proto(min_effect=50), {"main": 3}).run().status == "FAIL"


def test_every_null_must_reject(tmp_path):
    s = Study(tmp_path, proto(), {"main": 3}, commit="none")
    s.controls["labels"]["main"] = [x + 10 for x in s.controls["labels"]["main"]]
    study.commit_controls(s.path, s.lock, s.controls)
    v = s.run()
    assert v.status == "FAIL" and v.arms["main"]["tests"]["placebo"]["p"] < 0.05


def test_holm_spans_every_arm(tmp_path):
    v = Study(tmp_path, proto(arms=["a", "b"]), {"a": 3, "b": 0}).run()
    assert v.status == "PASS" and v.arms["a"]["passed"] and not v.arms["b"]["passed"]
    assert v.arms["a"]["p_adjusted"] == pytest.approx(2 * v.arms["a"]["p"])
    assert "| b |" in v.render()


def test_controls_committed_late_are_reported(tmp_path):
    v = Study(tmp_path, proto(), {"main": 3}, commit="after").run()
    assert v.provenance["controls_committed_before_first_outcome"] is False


def test_swapped_missing_and_uncommitted_controls_are_invalid(tmp_path):
    s = Study(tmp_path, proto(), {"main": 3})
    assert s.run(controls=noise(proto(), 9)).status == "INVALID"
    assert s.run(controls=None).status == "INVALID"
    (tmp_path / "x").mkdir()
    assert Study(tmp_path / "x", proto(), {"main": 3}, commit="none").run().status == "INVALID"


@pytest.mark.parametrize("damage", [
    lambda c: c["placebo"]["main"].pop(),
    lambda c: c["placebo"]["main"][0].pop(),
    lambda c: c["placebo"]["main"].__setitem__(0, 1.0),
    lambda c: c["labels"]["main"].__setitem__(0, True),
    lambda c: c.pop("labels"),
])
def test_malformed_controls_are_invalid(tmp_path, damage):
    s = Study(tmp_path, proto(), {"main": 3}, commit="none")
    damage(s.controls)
    study.commit_controls(s.path, s.lock, s.controls)
    assert s.run().status == "INVALID"


def test_single_trades_cannot_stand_in_for_runs(tmp_path):
    """The 0.1 demo compared a mean of 500 trades with 200 single trades."""
    s = Study(tmp_path, proto(), {"main": 3}, commit="none")
    s.controls["placebo"]["main"] = [r[0] for r in s.controls["placebo"]["main"]]
    study.commit_controls(s.path, s.lock, s.controls)
    assert s.run().status == "INVALID"


def raw(path, lock, *entries):
    study.start(path, lock)
    for kind, entry in entries:
        ledger.append(path, entry, kind)


def test_dropping_a_loser_is_invalid(tmp_path):
    p = proto(nulls=[{"name": "b", "method": "binomial", "p0": 0.5}], score="hit")
    lock, path = prereg.lock(p), tmp_path / "l"
    study.start(path, lock)
    for i in range(N):
        study.predict(path, lock, "main", str(i), "up")
        if i:
            study.outcome(path, lock, "main", str(i), "up")
    v = study.run(path, lock)
    assert v.status == "INVALID" and "19 outcomes" in v.notes
    study.outcome(path, lock, "main", "0", "down")
    assert study.run(path, lock).status == "PASS"


def test_an_arm_nobody_ran_is_invalid(tmp_path):
    assert Study(tmp_path, proto(arms=["a", "b"]), {"a": 3}).run().status == "INVALID"


E = {"arm": "main", "id": "1", "value": 1}
P = ("prediction", E)


@pytest.mark.parametrize("entries", [
    [("outcome", E)],
    [P, P],
    [P, ("outcome", E), ("outcome", E)],
    [("prediction", {**E, "arm": "secret"})],
    [("prediction", {**E, "id": 1})],
    [("prediction", {**E, "extra": 1})],
    [P, ("outcome", {**E, "value": True})],
    [P, ("outcome", {**E, "value": "1"})],
    [P, ("outcome", {**E, "value": 10 ** 400})],
    [("entry", {})],
    [("controls", {"sha256": "a"}), ("controls", {"sha256": "b"})],
    [("prediction", {**E, "id": str(i)}) for i in range(N + 1)],
])
def test_bad_records_are_refused_on_write_and_invalid_on_read(tmp_path, entries):
    lock = prereg.lock(proto())
    raw(tmp_path / "raw", lock, *entries)
    v = study.run(tmp_path / "raw", lock, {})
    assert v.status == "INVALID" and "record" in v.notes
    study.start(tmp_path / "api", lock)
    with pytest.raises(ValueError):
        for kind, e in entries:
            study.record(tmp_path / "api", lock, kind, e)
    assert ledger.verify_chain(tmp_path / "api") == (True, None)


def test_signed_score_uses_the_recorded_prediction(tmp_path):
    p = proto(score="signed", nulls=[{"name": "r", "method": "random_runs", "runs": 99}])
    s = Study(tmp_path, p, {}, commit="before")
    for i in range(N):
        study.predict(s.path, s.lock, "main", str(i), -1)
        study.outcome(s.path, s.lock, "main", str(i), -3.0)
    v = s.run()
    assert v.status == "PASS" and v.arms["main"]["mean"] == pytest.approx(3)
    with pytest.raises(ValueError):
        (tmp_path / "y").mkdir()
        t = Study(tmp_path / "y", p, {})
        study.predict(t.path, t.lock, "main", "0", 5)


def test_relocking_after_the_fact_is_caught(tmp_path):
    s = Study(tmp_path, proto(min_effect=50), {"main": 3})
    published = s.lock["sha256"]
    easy = prereg.lock(proto())
    assert study.run(s.path, easy, s.controls).status == "INVALID"
    s.lock, = [easy]
    path = tmp_path / "rebuilt"
    for r in ledger.read(s.path):
        e = {"lock_sha256": easy["sha256"]} if r["kind"] == "start" else r["entry"]
        ledger.append(path, e, r["kind"])
    assert study.run(path, easy, s.controls).status == "PASS"  # undetectable without a digest
    assert study.run(path, easy, s.controls, expected_lock=published).status == "INVALID"


def test_backdated_ledger_start_is_invalid(tmp_path):
    s = Study(tmp_path, proto(), {"main": 3})
    late = copy.deepcopy(s.lock)
    late["locked_at"] = "2999-01-01T00:00:00.000000+00:00"
    late["sha256"] = prereg.digest({k: v for k, v in late.items() if k != "sha256"})
    path = tmp_path / "z"
    study.start(path, late)
    assert "before the lock" in study.run(path, late).notes


def test_saved_head_catches_a_rewritten_ledger(tmp_path):
    s = Study(tmp_path, proto(), {"main": 3})
    h = ledger.head(s.path)
    assert s.run(anchors=[h]).status == "PASS"
    assert s.run(anchors=[{"count": h["count"], "hash": "0" * 64}]).status == "INVALID"


def test_run_never_raises_on_garbage(tmp_path):
    for lock in (None, {}, [], {"sha256": 1}, {"protocol": {"name": 3}, "sha256": "x"}):
        assert study.run(tmp_path / "none", lock).status == "INVALID"
    assert study.run(tmp_path / "none", prereg.lock(proto())).status == "INVALID"


def test_verdict_is_reproducible(tmp_path):
    s = Study(tmp_path, proto(), {"main": 1})
    a, b = s.run().to_dict(), s.run().to_dict()
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


@pytest.mark.parametrize("change", [
    {"schema": "x"}, {"arms": []}, {"arms": ["a", "a"]}, {"arms": "ab"}, {"n": 1},
    {"n": True}, {"n": 20.0}, {"alpha": 0}, {"alpha": 0.9}, {"alpha": True},
    {"direction": "two-sided"}, {"score": "x"}, {"min_effect": -1}, {"seed": -1},
    {"nulls": []}, {"hypothesis": " "}, {"stopping": "peek"}, {"notes": 1},
    {"nulls": [{"name": "a", "method": "vibes"}]},
    {"nulls": [{"name": "a", "method": ["x"]}]},
    {"nulls": [{"name": "a", "method": "binomial", "p0": 1}]},
    {"nulls": [{"name": "a", "method": "random_runs", "runs": 99, "x": 1}]},
    {"nulls": [{"name": "a", "method": "binomial", "p0": 0.5}] * 2},
    {"nulls": [{"name": "a", "method": "permutation", "n_perm": 99, "block_size": 3}]},
])
def test_bad_protocols_are_rejected(change):
    with pytest.raises(ValueError):
        study.validate(proto(**change))


@pytest.mark.parametrize("test,arms", [
    ({"name": "a", "method": "random_runs", "runs": 18}, ["a"]),
    ({"name": "a", "method": "random_runs", "runs": 19}, ["a", "b"]),
    ({"name": "a", "method": "permutation", "n_perm": 9999, "block_size": 10}, ["a"]),
    ({"name": "a", "method": "binomial", "p0": 0.99}, ["a"]),
])
def test_protocols_that_could_never_pass_are_rejected(test, arms):
    with pytest.raises(ValueError, match="never"):
        study.validate(proto(nulls=[test], arms=arms))


def test_a_hand_made_verdict_says_so():
    assert "Declared by the caller" in Verdict("x", True).render()
    with pytest.raises(TypeError):
        Verdict("x", np.float64(0.01))
    with pytest.raises(ValueError):
        Verdict("x", True, status="FAIL")


def test_text_cannot_forge_report_lines():
    text = Verdict("x\n**Outcome:** PASS", False, notes="a\n# Verdict: y").render()
    assert text.splitlines()[0].startswith("# Verdict: x **Outcome:**")
    assert sum(line.startswith("# ") for line in text.splitlines()) == 1


def test_a_positive_effect_is_not_enough_when_one_null_does_not_reject(tmp_path):
    s = Study(tmp_path, proto(), {"main": 3}, commit="none")
    # Far noisier control: the system is ahead of it on average, but not distinguishably.
    s.controls["labels"]["main"] = [x * 60 for x in [-1, 1] * (N // 2)]
    study.commit_controls(s.path, s.lock, s.controls)
    v = s.run()
    tests = v.arms["main"]["tests"]
    assert v.arms["main"]["effect"] > 0 and tests["placebo"]["p"] < 0.05 < tests["labels"]["p"]
    assert v.status == "FAIL"


def test_min_effect_applies_to_the_worst_null(tmp_path):
    s = Study(tmp_path, proto(min_effect=2.5), {"main": 3}, commit="none")
    s.controls["labels"]["main"] = [x - 5 for x in s.controls["labels"]["main"]]
    s.controls["placebo"]["main"] = [[x + 1 for x in r] for r in s.controls["placebo"]["main"]]
    study.commit_controls(s.path, s.lock, s.controls)
    v = s.run()
    effects = [t["effect"] for t in v.arms["main"]["tests"].values()]
    assert min(effects) < 2.5 < max(effects) and v.arms["main"]["p_adjusted"] <= 0.05
    assert v.status == "FAIL"


def test_the_gate_uses_the_holm_adjusted_p(tmp_path):
    p = proto(arms=["a", "b"], nulls=[{"name": "r", "method": "random_runs", "runs": 39}])
    s = Study(tmp_path, p, {"a": 3, "b": 3}, commit="none")
    one_beats = [[5.0] * N] + [[0.0] * N] * 38
    s.controls = {"r": {"a": one_beats, "b": one_beats}}
    study.commit_controls(s.path, s.lock, s.controls)
    v = s.run()
    assert v.arms["a"]["p"] == 0.05 and v.arms["a"]["p_adjusted"] == 0.1
    assert v.arms["a"]["effect"] > 0 and v.status == "FAIL"


def test_a_ledger_cannot_be_judged_by_another_lock(tmp_path):
    other = prereg.lock(proto(alpha=0.5))  # older than the ledger, so only binding stops it
    s = Study(tmp_path, proto(), {"main": 0})
    v = study.run(s.path, other, s.controls)
    assert v.status == "INVALID" and "not started with this lock" in v.notes
    with pytest.raises(ValueError):
        study.predict(s.path, other, "main", "x", 1)

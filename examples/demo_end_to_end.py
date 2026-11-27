"""End-to-end run: lock, record, test, verdict. No network, no cloud."""
import json
import tempfile
from pathlib import Path

import numpy as np

from nullwright import ledger, nulls, prereg
from nullwright.verdict import Verdict

PROTOCOL = {
    "hypothesis": "mean return of real entries exceeds random entries",
    "metric": "mean_return",
    "n_trades": 500,
    "stopping_rule": "fixed, no peeking",
    "null_model": "permutation of entry labels",
}

tmp = Path(tempfile.mkdtemp())
lock_path = tmp / "protocol.lock.json"
ledger_path = tmp / "predictions.jsonl"

rec = prereg.lock(PROTOCOL, lock_path)
print(f"1. protocol locked   sha256={rec['sha256'][:16]}...  intact={prereg.verify(rec)}")

for i in range(5):
    ledger.append(ledger_path, {"trade": i, "predicted_sign": 1, "horizon": "1d"})
ok, idx = ledger.verify_chain(ledger_path)
print(f"2. ledger written    records=5  chain_intact={ok}")

rng = np.random.default_rng(42)
real = rng.normal(0.0002, 0.01, 500)      # barely positive
random_entries = rng.normal(0.0, 0.01, 500)

p = nulls.permutation_test(real, random_entries, n_perm=5000, seed=1)
placebo = rng.normal(0.0, 0.01, 200)
pp = nulls.placebo_p(float(real.mean()), placebo)
luck = nulls.luck_percentile(float(real.mean()), placebo)
print(f"3. nulls             permutation_p={p:.4f}  placebo_p={pp:.3f}  luck_pct={luck:.1f}")

verdict = Verdict(
    name="demo-500-trades",
    passed=(p < 0.05 and luck > 95),
    metrics={"trades": 500, "mean_return": round(float(real.mean()), 6)},
    nulls={"permutation_p": round(p, 4), "placebo_p": round(pp, 3), "luck_percentile": round(luck, 1)},
    notes="Synthetic data. A system this close to noise should fail, and it does.",
)
print("4. verdict\n")
print(verdict.render())

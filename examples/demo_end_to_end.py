"""Four synthetic systems, one protocol: lock, predict, observe, verdict. No network."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from nullwright import prereg, study  # noqa: E402

N, RUNS = 100, 199


def simulate(name, edge, folder, drop_loser=False):
    protocol = {
        "schema": study.SCHEMA, "name": name, "arms": ["main"], "n": N,
        "hypothesis": "mean return per trade exceeds random entry",
        "nulls": [{"name": "random entry", "method": "random_runs", "runs": RUNS},
                  {"name": "labels", "method": "permutation", "n_perm": 999, "block_size": 5}],
        "notes": "Synthetic data.",
    }
    lock = prereg.lock(protocol)
    path = Path(folder) / f"{name}.jsonl"
    study.start(path, lock)

    rng = np.random.default_rng(42)
    # Each random run is a whole run of N trades, never a single trade.
    controls = {"random entry": {"main": rng.normal(0, 0.01, (RUNS, N)).tolist()},
                "labels": {"main": rng.normal(0, 0.01, N).tolist()}}
    study.commit_controls(path, lock, controls)

    returns = rng.normal(edge, 0.01, N)
    ids = [str(i) for i in range(N)]
    study.record_many(path, lock, [("prediction", {"arm": "main", "id": i, "value": "long"})
                                   for i in ids])
    outcomes = [("outcome", {"arm": "main", "id": i, "value": float(r)})
                for i, r in zip(ids, returns)]
    if drop_loser:
        del outcomes[int(np.argmin(returns))]
    study.record_many(path, lock, outcomes)
    return study.run(path, lock, controls)


with tempfile.TemporaryDirectory() as tmp:
    verdicts = [simulate("coin-flip", 0.0, tmp), simulate("real-edge", 0.008, tmp),
                simulate("losing", -0.008, tmp),
                simulate("dropped-loser", 0.008, tmp, drop_loser=True)]
for v in verdicts:
    print(f"{v.name}: {v.status}{'  (' + v.notes + ')' if v.status == 'INVALID' else ''}")
print("\n" + verdicts[1].render())

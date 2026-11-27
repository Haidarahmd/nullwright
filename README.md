# Nullwright

**Proof before profit.** An open harness that makes automated systems prove they beat luck
before anyone trusts them with money or lives.

Most claims about automated decision systems are unfalsifiable. A model reports a return, a
vendor reports an accuracy figure, and nobody can tell whether the result is skill or luck.
Nullwright is the missing half of that conversation: pre-registration, a tamper-evident record
of predictions made before the outcome was known, and null tests that say how often the same
result appears by chance.

## Why it exists

It was built to judge one automated trading system, and it worked: the system failed, the
verdict was published, and the system was shut down instead of being retuned until something
looked good. That case study is in [`examples/apex_case_study.md`](examples/apex_case_study.md).

The method generalises. Any system that makes a performance claim can be pointed at these four
pieces and asked a question it cannot dodge.

## The four pieces

1. **Pre-registration** (`nullwright.prereg`). Freeze the hypothesis, the metric, the sample
   size and the stopping rule *before* data is seen, and hash the file. Changing your mind
   afterwards breaks the hash.
2. **Hash-chained ledger** (`nullwright.ledger`). Every forward prediction is appended with the
   previous record's hash. Editing or deleting a record breaks the chain, and `audit` reports
   the exact index.
3. **Null tests** (`nullwright.nulls`). Permutation tests, placebo runs and luck percentiles.
   The question is not "did it work" but "does it beat what randomness produces".
4. **Verdict** (`nullwright.verdict`). A pass or fail with its metrics, its null results and its
   notes, rendered as the markdown a reviewer reads.

## Quick start

```bash
python -m nullwright lock protocol.json -o protocol.lock.json
python -m nullwright verify protocol.lock.json
python -m nullwright append predictions.jsonl '{"pred": 0.71, "horizon": "1d"}'
python -m nullwright audit predictions.jsonl
```

```python
from nullwright import prereg, ledger, nulls
from nullwright.verdict import Verdict

lock = prereg.lock({"hypothesis": "edge over random entry", "n_trades": 500})
assert prereg.verify(lock)                      # False if the protocol was edited

p = nulls.permutation_test(real_returns, random_returns, n_perm=10000)
v = Verdict(name="my-system", passed=(p < 0.05), nulls={"permutation_p": round(p, 4)})
print(v.render())
```

## Design constraints

- **Pure stdlib plus numpy.** No frameworks, no services, no cloud calls. `pandas` is optional
  and only used in examples. This is deliberate: an audit tool that needs a vendor is not an
  audit tool.
- **Self-hosted.** Runs offline. Nothing leaves the machine.
- **Negative results are first-class.** A FAIL verdict is a successful run, not an error.

## Status

`0.1.0`, early. Core is implemented and covered by 11 tests. Next: report rendering for
multi-arm studies, a registry of published negative results, and adapters so the harness can be
pointed at a non-trading system without rewriting the nulls.

## Licence

MIT. See `LICENSE`.

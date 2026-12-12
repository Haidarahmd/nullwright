# Nullwright

**Proof before profit.** An open harness that makes automated systems prove they beat luck
before anyone trusts them with money or lives.

Most claims about automated decision systems are unfalsifiable. A model reports a return, a
vendor reports an accuracy figure, and nobody can tell whether the result is skill or luck.
Nullwright is the missing half of that conversation: pre-registration, a tamper-evident record
of predictions made before the outcome was known, and null tests that say how often the same
result appears by chance.

## Why it exists

It came out of Apex Terminal X, a trading system that failed its tests and was closed. The written
rules and null tests there were real, but they were spread across several studies and no outsider
could check the order in which things happened. The case study, including a correction to what this
project first claimed about it, is in [`examples/apex_case_study.md`](examples/apex_case_study.md).

The method generalises. Any system that makes a performance claim can be pointed at these four
pieces and asked a question it cannot dodge.

## The four pieces

1. **Pre-registration** (`nullwright.prereg`). Freeze the arms, the sample size, the nulls and the
   threshold *before* data is seen. Compare with a published digest to catch a re-lock.
2. **Hash-chained ledger** (`nullwright.ledger`). Every prediction and outcome carries the previous
   hash and its own time. Edits break the chain at an exact index; a published head also catches
   truncation and rebuilding.
3. **Null tests** (`nullwright.nulls`). Random runs, block permutation, exact binomial, and Holm
   correction. The question is not "did it work" but "does it beat what randomness produces".
4. **Verdict** (`nullwright.study`). PASS, FAIL or INVALID, *computed* from the other three.

## Quick start

```bash
pip install .
python examples/demo_end_to_end.py
```

Write `protocol.json` (see [`docs/METHOD.md`](docs/METHOD.md)), then:

```bash
python -m nullwright lock protocol.json -o protocol.lock.json      # publish the digest it prints
python -m nullwright start ledger.jsonl protocol.lock.json
python -m nullwright controls ledger.jsonl protocol.lock.json controls.json
python -m nullwright predict ledger.jsonl protocol.lock.json main trade-1 1
python -m nullwright head ledger.jsonl -o head-1.json              # publish this too
python -m nullwright outcome ledger.jsonl protocol.lock.json main trade-1 0.0042
python -m nullwright run ledger.jsonl protocol.lock.json --controls controls.json     --expect <published digest> --head head-1.json
```

Values are JSON. Use `-` for stdin or `@file` to avoid shell quoting. Exit codes: 0 done (PASS or
FAIL), 1 check failed, 2 input error, 3 INVALID. From Python, `study.record_many()` writes a batch
with one disk flush.

A verdict says the record is consistent and the result beats its nulls. It cannot say the data is
true or that nothing was left out. Read [the known limits](docs/METHOD.md#known-limits).

## Design constraints

- **Pure stdlib plus numpy.** No frameworks, no services, no cloud calls. This is deliberate: an
  audit tool that needs a vendor is not an audit tool.
- **Self-hosted.** Runs offline. Nothing leaves the machine.
- **Negative results are first-class.** A FAIL verdict is a successful run, not an error.

## Status

`0.2.0`, early. Breaking changes from 0.1: `permutation_test` is one-sided by default, bad numbers
raise, locks and ledgers use a new format (0.1 locks still verify; 0.1 ledgers do not), and a missing
ledger is no longer "intact". Next: a registry of published negative results.

## Licence

MIT. See `LICENSE`.

# Method

The harness answers one question: **is this result distinguishable from chance?**

## Order of operations

1. **Write the protocol.** Hypothesis, metric, sample size, stopping rule, null model.
2. **Lock it.** `prereg.lock()` hashes the canonical JSON. Any later edit changes the hash.
3. **Record predictions as they are made.** `ledger.append()` chains each entry to the previous
   hash. The ledger must be written forward, never backfilled.
4. **Run the nulls.** Permutation test on real versus random. Placebo p from placebo runs. Luck
   percentile from random-entry runs.
5. **Render the verdict.** Pass or fail, with metrics and nulls attached.
6. **Publish either way.** A FAIL is a result.

## What counts as evidence

- `p < 0.05` on a permutation test, *and* a luck percentile above 95, *and* survival of placebo
  runs. One of the three is not enough; a system can pass one null and fail another.
- Effect size and sample size are reported next to every p-value. A p-value alone is not a
  finding.

## Known limits

- The ledger proves the record was not edited, **not** that the predictions were genuine. Write
  it forward.
- Permutation tests assume exchangeability. Serial correlation in returns violates that, so
  block permutation is needed for intraday data and is not yet implemented.
- Nulls test a single metric. A system optimised on five metrics and reported on the best one
  still passes here. Report the protocol, not the winner.

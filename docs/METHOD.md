# Method

The harness answers one question: **is this result distinguishable from chance?**

## Order of operations

1. **Write the protocol.** Every arm, the sample size, the nulls, the direction, the threshold.
2. **Lock it, and publish the digest** somewhere you do not control. The hash proves the protocol
   did not change. Only the publication proves *when* it existed.
3. **Start the ledger.** Its first record names the lock, so the two cannot be mixed and matched.
4. **Commit the controls** before the first outcome. The report says whether you did.
5. **Record every prediction, then every outcome.** Publish the ledger head as you go.
6. **Run.** The verdict is computed from the lock, the ledger and the controls.
7. **Publish either way.** A FAIL is a result.

## Protocol

```json
{
  "schema": "nullwright/1",
  "name": "my-system",
  "hypothesis": "mean return per trade exceeds random entry",
  "arms": ["main"],
  "n": 100,
  "nulls": [
    {"name": "random entry", "method": "random_runs", "runs": 199},
    {"name": "labels", "method": "permutation", "n_perm": 9999, "block_size": 5}
  ]
}
```

Optional: `alpha` (0.05), `direction` (`greater` or `less`), `min_effect` (0), `seed` (0), `notes`,
and `score`:

| `score` | meaning | outcome |
|---|---|---|
| `value` | the outcome itself | a number |
| `signed` | prediction (-1 or 1) times outcome | a number |
| `hit` | 1 if prediction equals outcome, else 0 | any JSON value |

Nulls:

| `method` | compares the mean score with | fields | controls |
|---|---|---|---|
| `random_runs` | whole random runs of `n` observations each | `runs` | `runs` lists of `n` numbers, per arm |
| `permutation` | one control group, shuffling labels in blocks | `n_perm`, `block_size` | `n` numbers, per arm |
| `binomial` | a fixed rate; needs scores of 0 or 1 | `p0` | none |

The controls file is `{"<null name>": {"<arm>": [...]}}`. Unknown fields are rejected, and so is a
protocol that could never pass.

## What counts as evidence

- An arm passes when **every** null rejects at `alpha` after Holm correction across **all** declared
  arms, and its smallest effect is positive and at least `min_effect`.
- The study passes if any arm does. Every arm is printed, with its sample size and effect.
- The study is **INVALID**, neither pass nor fail, if anything is missing, duplicated, undeclared or
  out of order. Dropping a losing observation is the standard way to cheat.
- Luck percentile and placebo p are the same comparison. They count once.

## Known limits

Read these before trusting a PASS.

- **The harness cannot see what you did not record.** Ten private studies and one published PASS look
  like one study. Ten ledgers against one lock do too.
- **Timestamps come from the local clock.** A whole ledger can be fabricated in an afternoon. Only
  heads published as you went show that predictions came before outcomes.
- **Nothing checks that outcomes or controls are true**, or that random runs were generated fairly.
- **A hash chain has no secret.** Anyone can rebuild it. Compare with saved heads.
- **Permutation assumes exchangeable blocks.** Choose `block_size` much longer than the correlation.
  Blocks reduce the error without removing it: on AR(1) data with coefficient 0.8 and 200
  observations, a nominal 5% test falsely rejected 29% of the time unblocked and 7.5% with blocks
  of 20 (600 simulations).
  `random_runs` assumes the runs are drawn the way the system would be under no skill.
- **`binomial` assumes independent trials.**
- **Holm covers the arms in one lock.** It does not cover other studies.

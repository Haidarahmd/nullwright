# Case study: Apex Terminal X, closed on evidence

Apex Terminal X was a self-hosted trading system. It went through several builds, failed the tests
below, and was closed. Nullwright was written afterwards and was not used to produce these results.

**Correction.** An earlier version of this page described one pre-registered experiment: a lock, a
hash-chained ledger and random-entry nulls, all fixed before a single 100-day verdict. That was
wrong. Those pieces came from different studies, and the 100-day run had none of them. The timeline
below replaces it.

## Timeline (2026)

| Date | What happened | Locked or gated first? | Null test? | Result |
|---|---|---|---|---|
| 6 Sep | 100-day backtest, 6 arms | No hash lock found | No | Every patched arm lost |
| 3 Oct | Forward study locked (`ab9d4472`) | Yes, with the caveat below | Matched control, planned | Stopped before a verdict |
| 4 Oct | Breakout strategy against a placebo | Yes, by lock file | Block-permutation placebo | Not distinguishable from luck |
| 11 Oct | Replay of rev8 | Gate written before the results | Random entry | 23rd percentile; gate was 95th |
| 27 Oct | 12-month backtest, 40 coins | No | No | Lost after fees |
| 30 Oct | Project closed | | | "No edge" |

## The 100-day backtest

GateIO 15-minute data for BTC, ETH and SOL, about 29 May to 6 September: 89.2 evaluable days.

| Arm | Trades | Return | Sharpe |
|---|---|---|---|
| Unpatched engine | 11 | +1.03% | 0.58 |
| RUN 1, RUN 2 (identical) | 559 | -50.76% | -7.36 |
| SPEC-2a | 461 | -45.40% | -6.89 |
| SPEC-2b | 461 | -46.08% | -7.00 |
| SPEC-3 | 588 | -57.32% | -8.52 |

How to read it:

- **The drawdown guard was off.** These runs were meant to expose the raw signals. With the guard
  on, RUN 1 made 18 trades, lost 2.78%, then halted permanently on 12 June.
- **The configuration had been tuned.** RUN 1 lowered the signal thresholds. It had returned +3.37% on
  a 30-day window that overlaps this one. The longer window showed that result was regime luck.
- **There was no null test.** A 50% loss is plainly bad, but this run does not measure distance from luck.
- **One decision rule was written down.** SPEC-2c said to cut the Fibonacci strategy if it stayed
  negative behind its new gate. Notes by AI agents on the team that had not yet seen the result record that rule.
  They were saved hours after the run finished, so they do not prove which came first.

Deployment was refused on 7 September.

## What came after

**It was iterated on.** A subset of the 559 trades looked profitable (37 breakout trades). It was
treated as unproven, and later builds and setups were tried. Calling this "shut down rather than
retuned" would be false. The fair description is *iterated, then closed on evidence*.

**Placebo, 4 October.** Four arms of the breakout strategy were run against block-permuted markets.
Placebo p ranged from 0.139 to 0.921, so no arm was distinguishable from luck. It did beat an
arbitrary-entry control. The reading was "unproven", not "disproven".

**Random entry, 11 October.** The rev8 build made 1,249 trades on 20 perpetual contracts, 15 June to
15 August, averaging -0.19R. That ranked at the 23rd percentile of 40 random-entry runs. The gate
required the 95th and was timestamped before the results.

**Twelve months, 27 October.** On 40 coins, fees included, the full setup list averaged -0.106R over
32,704 trades. The narrowed list averaged -0.039R over 4,737, and was break-even before fees. The
coins were chosen by present-day standing, which if anything flatters the result.

## The forward study, and what its lock proves

Lock `ab9d4472` was made at 03:35 UTC on 3 October. The observation window had opened on 1 October, so
the lock was **not** made before the window opened. The protocol records that no trade in the window
had completed. The study was stopped on 30 October without a verdict. It is not evidence for or against
the system.

## How far to trust this page

- **The September figures come from a saved export by one of those agents.** The raw trade list and the harness have not
  been published, so a reader cannot reproduce them.
- **The project repository is private.** Its closing record cannot be checked by an outside reader.
- **Local timestamps can be edited.** The October research locks entered version control together with
  their results or code, so history alone does not prove the order.

## Why this is the argument for the tool

Apex had written rules, null tests and honest reporting of failures. It did not have one unbroken
record that a stranger could check. Even its own write-up ended up claiming more than the evidence
could carry, and nothing in the process stopped it.

That is the gap: anchor the lock somewhere public **before** the data exists, record every arm, and let
the verdict be computed from the record instead of told from memory.

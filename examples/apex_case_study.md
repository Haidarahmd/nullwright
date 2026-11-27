# Case study: Apex Terminal X, a system that failed its own test

Nullwright exists because of this. It is the worked example, including the outcome nobody
enjoys publishing.

## What was built

An automated futures trading system in Python: data adapters, signal generation, a forward
tracker, and roughly 12,000 lines of code across the engine and its tooling.

## What was done before results were seen

- A protocol was written and **locked by hash** (`ab9d4472`) before the evaluation window
  opened: instruments, metric, sample size and stopping rule.
- Every forward prediction was appended to a **hash-chained ledger**, so the record of what the
  system predicted, and when, could not be rewritten later.
- Nulls were defined up front: random-entry **placebo** runs, **luck** percentile, and a
  **kill ledger** for anything switched off, with the reason recorded.

## The verdict

A 100-day evaluation, 89.2 evaluable days, 559 trades.

- Return: **-50.76%**
- Sharpe: **-7.36**

The system did not beat its nulls. There was no edge.

## What happened next

The system was **shut down on 30 October 2026** rather than retuned until a favourable window
appeared. The negative result was published to the project record and the code was preserved
for reproduction, not for relaunch.

## Why this is the argument for the tool

Retuning after a failure is the default behaviour of anyone under pressure, and it destroys the
only thing that makes a performance claim worth reading: that it was made before the outcome was
known. Pre-registration plus a hash chain makes the honest answer the cheap one, and makes the
dishonest one visible.

The engine is not the contribution. The willingness to kill it, on evidence, is.

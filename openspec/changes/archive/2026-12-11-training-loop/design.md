# Design

## Context

See the proposal. The 2% game share and the 2,048-token context were decided on 2026-12-10 (Serena
memory `decisions/phase-3-model`).

## Goals / Non-Goals

**Goals:** a training run that can be stopped and continued without changing its result.

**Non-Goals:** see "Out of scope" in the proposal.

## Decisions

**D1. The data order is computed, not stored.** Windows come in blocks of 1,000 with exact counts per
stream, in an order drawn from (seed, block). A stream's k-th window comes from a shuffle drawn from
(seed, stream, pass). So the batch of step n needs nothing but n, and resume cannot drift. The game
sources form one stream, which gives every game text the same number of readings.

**D2. A checkpoint holds weights, optimizer state, step and the run's identity.** The model has no
dropout, so no random state is needed. The identity is everything that affects the result: config,
model, tokenizer fingerprint and token files. Intervals are left out, so they can be changed.

**D3. One log line per step, kept in step with the checkpoint.** Continuing drops lines newer than
the checkpoint. A step takes over a second, so logging each one costs nothing.

**D4. Data is read in the main process.** A step needs about a hundred kilobytes; a loader process
would add complexity for no speed.

**D5. An unreadable checkpoint stops the run.** Falling back silently is the stale-resume bug
Lyra hit; the user decides.

**D6. Repeatable GPU math.** Flash Attention's default backward pass gives slightly different results
each time, so two runs differed from step 2. PyTorch's deterministic mode makes it repeatable, at
a cost of about 10% in speed.

## Risks / Trade-offs

- Each file's last incomplete window (under 2,048 tokens) is never read: negligible.

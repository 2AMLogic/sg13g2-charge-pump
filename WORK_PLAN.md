# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. The `_Generated:` stamp at the top of the generated region dates the snapshot; `git log -1 -- WORK_PLAN.md` finds the merge that wrote it.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T03:42:47Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#13**: spec: proposed target spec and first decision record (output voltage) *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#1**: Take the draft target spec through EE and market review
- **#20**: Size the doubler's switches, flying capacitors and clock, and report efficiency and ripple

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1**: Take the draft target spec through EE and market review
- **#20**: Size the doubler's switches, flying capacitors and clock, and report efficiency and ripple

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#24**: sim: add batch sizing and charge accounting for the doubler

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#13**: spec: proposed target spec and first decision record (output voltage) — closes #1 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#1**: Take the draft target spec through EE and market review *(curated)*
- **#20**: Size the doubler's switches, flying capacitors and clock, and report efficiency and ripple *(curated)*

## Proposed (Architect / Hermit)

- **#7**: Build the toolchain evidence summary only in harness run *(hermit)*
- **#17**: Use the parsed subset reason directly in harness run *(hermit)*
- **#23**: Make the clock bench reuse the topology bench's batch-unit hash checks *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 1 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 1 |
| Curated | 2 |
| Architect / Hermit proposals | 3 |
| Active epics | 0 |
<!-- guide:plan-body:end -->

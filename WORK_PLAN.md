# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. The `_Generated:` stamp at the top of the generated region dates the snapshot; `git log -1 -- WORK_PLAN.md` finds the merge that wrote it.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T06:31:22Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#13**: spec: proposed target spec and first decision record (output voltage) *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#1**: Take the draft target spec through EE and market review
- **#36**: Isolate and discharge the pump output when disabled or when supply is lost, and record disabled-state current *(held)*
- **#37**: Run the closed-loop pump over the PVT and capacitor grid for regulation, stress, ripple and efficiency *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1**: Take the draft target spec through EE and market review
- **#7**: Build the toolchain evidence summary only in harness run
- **#35**: Close the regulation loop around the doubler with a VIN-powered limited clock rail and enable

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#30**: sim: build the toolchain evidence summary only in harness run *(held)*
- **#41**: Regulate the SG13G2 doubler with a VIN-powered clock rail

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#13**: spec: proposed target spec and first decision record (output voltage) — closes #1 *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#1**: Take the draft target spec through EE and market review *(curated)*
- **#35**: Close the regulation loop around the doubler with a VIN-powered limited clock rail and enable *(curated)*
- **#36**: Isolate and discharge the pump output when disabled or when supply is lost, and record disabled-state current *(curated)* *(held)*
- **#38**: Write the decision record of qualified ranges and proposed electrical limits for the pump *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#33**: Remove the unused exit-code override from MIM study command wrappers *(hermit)*
- **#39**: Remove the unused local-only raw-evidence mode from the sim harness *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 4 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 1 |
| Curated | 4 |
| Architect / Hermit proposals | 2 |
| Active epics | 0 |
<!-- guide:plan-body:end -->

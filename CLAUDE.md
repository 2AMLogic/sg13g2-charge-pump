# sg13g2-charge-pump — agent instructions

Open-source canary block: a regulated boost charge pump on the IHP SG13G2 PDK,
designed and verified by AI agents — an **analog** block.

- **PDK**: IHP SG13G2 (open PDK).
  Schematics in xschem, simulation in ngspice.
  Layout, DRC, and LVS go through klayout-tools (`klt`).
- **Friction protocol (the canary's job)**: every time klayout-tools is
  awkward, missing a capability, or wrong for what you need, file an issue at
  `2AMLogic/klayout-tools` describing the tool gap generically — that tracker is
  scoped to the tool, so keep design-specific detail (spec values, this repo's
  content) out of it and describe the gap, not the design.
- **Verification is the product**: no claim without a testbench. Recorded
  results are append-only evidence; a result is not superseded by deletion, it
  is superseded by a later record that says why.
- Spec changes go through `spec/` with a decision record. Agents do not relax
  the ratified spec to make a result pass.
- **Ratification is a merged PR, and the status line merges with it.**
  Open the record's PR with `Status: proposed`. When ready, set
  `Status: RATIFIED` or mark only the ratified rows for a partial ratification.
  Push the status change in the ratifying PR before requesting any review.
  A change to a spec row or bound needs an EE review and a market review; a
  process record (no spec row or bound) needs only the EE review, and a record
  whose classification is unclear gets both. The reviewers must be distinct,
  and neither may have authored the PR or the design. They follow
  centrally pinned instructions and record their reviews against that head.
  Once the operator ratifies and `2am/ratification` turns green, merge that
  head. If you push again, repeat the reviews that apply on the new head
  before the operator ratifies it. Keep reviewer files out of this repo.

- **Every device stays inside its own rating, at every instant.** The likeliest
  mistake here is to copy a 5 V pump from a sibling process. SG13G2 has no 5 V
  device: `sg13_hv_nmos` / `sg13_hv_pmos` are limited to 3.3 V gate-to-source
  and `sg13_lv_nmos` / `sg13_lv_pmos` to 1.65 V. Check every terminal pair,
  body and well of every device over the whole transient, including startup,
  load steps and shutdown. A 3.3 V supply at +10 % is 3.63 V and is already
  over the gate limit, so no gate may be driven rail to rail from `VIN`.
  A breakdown voltage is not an operating limit. If a limit is not published,
  write `OPEN`; do not guess one.
- **Count the flying-capacitor plate parasitic in every efficiency number.**
  The PDK's `cap_cmim` model leaves plate-to-substrate capacitance to
  extraction, so a schematic run without an explicit parasitic is optimistic.

## Harness bootstrap

Extend the generic core already in `sim/harness/`; do not copy a sibling's
harness whole. Two siblings supply the missing halves (issue #2):

- `2AMLogic/sg13g2-comparator` for the process: compiling and loading the PDK's
  Verilog-A models, the section names, and the order of lines in a deck.
- `2AMLogic/sky130-charge-pump` for the block: the stress checker
  (`sim/harness/soa.py`), the planted-fault bench and the 45-corner grid.

<!-- BEGIN LOOM ORCHESTRATION -->
This repository uses [Loom](https://github.com/2AMLogic/loom) for AI-powered development orchestration — see the Loom repository for the full guide (roles, labels, worktrees, configuration). When installed, Loom also writes a locally-substituted copy of that guide to `.loom/CLAUDE.md`.

Work is coordinated through `loom:` labels on issues and pull requests, and the same roles run either under `loom-daemon` or by hand in an attended session — daemon mode is optional. Create the labels once with `.loom/scripts/sync-labels.sh` (an install ships `.github/labels.yml` but does not create the labels on the forge). A pull request ready for review carries `loom:review-requested`; Judge reviews it and applies `loom:pr` (approved) or `loom:changes-requested`; Doctor fixes a `loom:changes-requested` pull request and returns it to `loom:review-requested`. Only a `loom:pr` pull request gets merged, and always via this repo's merge script (`.loom/scripts/merge-pr.sh`) — never a raw forge merge command such as `gh pr merge`. Full state machine: `.loom/docs/label-state-machine.md`.
<!-- END LOOM ORCHESTRATION -->

<!-- BEGIN REPO-SKILLS -->
This repository has [Repo Skills](https://github.com/2AMLogic/repo) v0.31.17 installed —
general repository hygiene and environment commands invoked as `/repo:<command>`. Run
`/repo:help` for the command list, or see `.claude/skills/repo/SKILL.md` for the full
guide. Hygiene commands apply safe, reversible fixes by default and report each
change; run with `--ask` to review first, and `--prune` to allow irreversible
removals. Managed by `install.sh` — edit outside the markers only.
<!-- END REPO-SKILLS -->

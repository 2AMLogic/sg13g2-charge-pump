# sg13g2-charge-pump

A regulated boost charge pump on the [IHP SG13G2](https://github.com/IHP-GmbH/IHP-Open-PDK) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — xschem + ngspice, with layout, DRC, and LVS through klayout-tools.

It is meant to raise a 3.3 V on-chip supply to a regulated, higher output voltage
using only on-chip capacitors and switches, with no inductor. The output
voltage is still open. The sibling blocks on other processes make 5.0 V, but
SG13G2 has no transistor rated for 5 V on its gate, so whether that output is
safe here is the first question this repo has to answer.

## Status

```
Area (measured, post-layout): not yet measured
Design stage: schematic-sim
```

<!-- The two fields above are a fixed-location summary a chip-level integrator reads without parsing
     the prose below, so the keys, their spelling, and their order do not change.

     Area (measured, post-layout): the as-built area of a DRC-clean,
     LVS-matched layout, as a number with units (e.g. 1.059 mm²), taken from
     this repo's own committed measurement. Never a target, a plan, or an
     estimate — the ratified bound is the AREA row of the target-specification
     table below. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

The integrated SG13G2 doubler now regulates by skipping clock pulses. With a
3.3 V input at 27 °C, its simulated mean output was 5.002 V at no load,
4.974 V at 10 mA and 5.002 V after load release. The reference is a model of a
trimmed 1.050 V input. The proposed output target still awaits review in #1.
[Integrated circuit and transient results](design/regulation.md)

The nominal run and the targeted hot-corner run both scored `INCOMPLETE`.
Several terminal pairs lack published operating limits. The full corner grid,
disabled-state isolation, output discharge and layout remain open.
[Device stress limits](spec/decision-records/DR-0002-stress-limits.md)

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using IHP SG13G2, not just this repo.

## Target specification (DRAFT — engineering to ratify, see issue #1)

See the [proposed specification](spec/target-spec.md) for each row's status and
[DR-0001](spec/decision-records/DR-0001-output-voltage.md) for the reasoning.
The table below is the earlier draft.

| Parameter | Target | Stretch | Source |
|---|---|---|---|
| Input supply (`VIN`) | 3.3 V ± 10 % (2.97–3.63 V), −40 °C to 125 °C | — | [`sky130-charge-pump`](https://github.com/2AMLogic/sky130-charge-pump#target-specification-draft--engineering-to-ratify-see-issue-1) draft; same input range as [`sg13g2-ldo`](https://github.com/2AMLogic/sg13g2-ldo) |
| Regulated output (`VOUT`) | OPEN. Sibling value 5.00 V ± 4 % | OPEN | `sky130-charge-pump` draft. Its switches are 5 V devices; SG13G2 has none |
| Load current | ≥ 10 mA at every corner | OPEN | `sky130-charge-pump` and [`gf180-charge-pump`](https://github.com/2AMLogic/gf180-charge-pump) drafts |
| Output ripple at 10 mA | OPEN. Sibling value ≤ 60 mVpp with 100 nF outside the block | OPEN | `sky130-charge-pump` draft; depends on capacitor size and clock, re-derive |
| Power efficiency | OPEN. Sibling value ≥ 60 % at 5–10 mA, `tt`, 27 °C | OPEN | `sky130-charge-pump` draft. An ideal doubler from 3.3 V to 5.0 V cannot exceed 5.0 / 6.6 = 75.8 % |
| Startup from `EN` | OPEN. Sibling value ≤ 50 µs into 1 nF | OPEN | `sky130-charge-pump` draft; a soft start needed for stress may use up this time |
| Shutdown current (`EN` = 0, 27 °C), and output state in shutdown | OPEN. Sibling value ≤ 1 µA; output state not defined | OPEN | `sky130-charge-pump` draft |
| Gate stress, high-voltage devices | gate-to-source ≤ 3.3 V at every instant, startup and shutdown included, with L ≥ 0.6 µm (NMOS) or ≥ 0.5 µm (PMOS) | — | [SG13G2 process specification](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/v0.3.0/ihp-sg13g2/libs.doc/doc/SG13G2_os_process_spec.pdf) rev. 1.2, §2.4 to §2.6 (stated at 27 °C) |
| Gate-to-drain, gate-to-body, drain-to-source and well stress | OPEN. Only a drain-to-source breakdown minimum is published: 5.3 V (NMOS and PMOS), 5.2 V (isolated NMOS). That is not an operating limit | — | same document |
| Forward bias of any body or well junction | OPEN. Siblings check ≤ 0.3 V; the gf180 design does not meet it | — | `sky130-charge-pump` stress checker; `gf180-charge-pump` topology record |
| Area | OPEN. Siblings: ≤ 0.65 mm² draft (sky130), 0.58 mm² drawn (gf180) | OPEN | MIM density here is 1.5 fF/µm² (1.35–1.65), below the 2 fF/µm² of both siblings, so the same capacitance needs about a third more area |

`OPEN` means no value is proposed yet. A sibling value is quoted to show what
has to be re-derived; it is not a target of this repo.

Issue #1 takes this target spec through review. A separate EE reviewer and a
separate market reviewer, neither the author of the PR or of the design, read centrally pinned
instructions and record their reviews against the PR's current head; the
operator then ratifies, and the `2am/ratification` status turns green. The
review instructions are not stored in this repo, and a new push to the PR
starts the reviews over.

## Repo layout

```
design/        schematics (xschem)
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
sim/           analog testbenches + PVT corner results
spec/          ratified spec + decision records
```

- [Work plan](WORK_PLAN.md) tracks the current backlog and review queue.
- [Work log](WORK_LOG.md) records merged pull requests and closed issues.

## License

Apache License 2.0 — see [LICENSE](LICENSE).

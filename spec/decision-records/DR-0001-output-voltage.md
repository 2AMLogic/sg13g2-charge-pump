# DR-0001: Output voltage and the first target specification

**Status: proposed**
**Date:** 2026-12-28
**Issue:** #1
**Changes:** creates [`../target-spec.md`](../target-spec.md).
**Reviews needed:** EE and market (it sets spec rows).

No circuit has been simulated. Every number here is arithmetic or a citation.

## Decision

1. Propose **3.3 V ± 10 % in, 5.00 V ± 4 % out, ≥ 10 mA** as the design target.
2. The output row is **conditional and not up for ratification now**. It waits
   for the transient stress study (#5) to show that every published limit
   holds, and for a disposition of the pairs that have no published limit
   ([DR-0002](DR-0002-stress-limits.md) leaves them `OPEN`). 5.0 V is not shown
   to be safe on this process.
3. Ratify now only rows 1 (input) and 8 (HV gate stress). Row 3 (load) waits: its
   test condition needs row 2, and its value has no measured need behind it.
4. If #5 cannot meet 5.0 V, a new record proposes the highest output at which
   every published limit holds. The stress limits are not relaxed to keep 5.0 V.

## Outputs compared

### A: 3.3 V in, 5.0 V out

- **Stages.** One cross-coupled doubler. Ideal unloaded output is `VIN` plus the
  clock swing: 5.94 V at 2.97 V with the swing equal to `VIN`.
- **Gates.** In an ideal doubler a switch gate sees the clock swing, not `VOUT`.
  So a clock rail at or below 3.3 V may keep row 8. This is an argument, not a
  result (#5). No gate may be driven rail to rail from `VIN`, since 3.63 V is
  over the limit.
- **Flying capacitance.** Output resistance of an ideal two-phase doubler is
  1 / (f × C_total). From 2.97 V to 4.80 V at 10 mA there is 1.14 V to spend,
  114 Ω, so f × C ≥ 8.8 mS: 88 pF at 100 MHz, about 0.065 mm² at
  1.35 fF/µm². Switch resistance, parasitics and a reduced swing all raise it.
- **Efficiency ceiling.** A doubler draws at least twice the load current:
  `VOUT` / (2 × `VIN`) = 84.2 % at 2.97 V, 75.8 % at 3.3 V, 68.9 % at 3.63 V.
- **Risk.** `VOUT` can reach 5.2 V. Anything that holds it off to ground (the
  shutdown discharge switch, a shunt) sees that voltage unless stacked, 0.1 V
  under the 5.3 V HV breakdown **minimum** (0 V under the 5.2 V of the
  isolated NMOS) and with no published operating limit. The output PMOS has
  its n-well at `VOUT`, so its gate must not go to ground while `VOUT` is up (the same oxide that limits `VGS` to 3.3 V).
  Unregulated, the ideal output is `VIN` plus the clock rail, up to 6.9 V:
  regulation and soft start are part of staying legal.
- **Load.** No SG13G2 gate is rated for 5 V. The consumer is off-chip, or an
  on-chip structure that does not put 5 V on a gate.

### B: 1.2 V in, 3.3 V out

- **Stages.** At the low supply (1.08 V, −10 %) an ideal single doubler gives
  2.16 V. Two stages give 3.24 V against a 3.168 V floor (3.3 V − 4 %), leaving
  72 mV for all losses. It needs **three stages** (4.32 V ideal).
- **Flying capacitance.** For an N-stage Dickson pump with the total flying
  capacitance split equally, output resistance is N² / (f × C_total). With
  1.152 V of headroom at 10 mA (115 Ω) and N = 3, f × C ≥ 78 mS: 781 pF at
  100 MHz, about 0.58 mm². That is nine times A, and already about the whole
  sibling area budget. Two stages would need about 4 mm².
- **Efficiency ceiling.** `VOUT` / (4 × `VIN`) = 68.8 % at 1.2 V, 62.5 % at
  1.32 V.
- **Switches.** 3.3 V nodes need HV devices (threshold up to 0.77 V, PS p. 9)
  with only about 1.08 V of clock, so gate boosting would be needed.
- **Stress.** Lower internal voltages than A, but **not free of rating
  problems**: 3.3 V + 4 % is 3.43 V, over the 3.3 V HV gate limit for any load
  that puts `VOUT` on a gate. A legal version would have to target about
  3.17 V ± 4 %.

### Why A

B changes the input rail the block is meant to run from, needs about nine times
the flying capacitance and a harder switch drive, has a lower efficiency
ceiling, and at 3.3 V ± 4 % does not itself clear the gate limit. Its real
advantage is that no node needs to sit near 5 V. A's weakness is exactly that,
which is why row 2 is conditional.

For the market review: A keeps the sibling blocks' output, but SG13G2 has no
5 V transistor to load it with. If no user needs 5 V from an SG13G2 die, the
right answer may be a lower output from 3.3 V, and this record should be sent
back.

## Other rows

**Load current, ≥ 10 mA.** Carried from the `sky130-charge-pump` and
`gf180-charge-pump` drafts; the gf180 value came from another block's
assumption, not from a measured need. It is proposed so the design has a fixed
load to size against. It is not ratified here. The market review should confirm
or replace it, and a further record ratifies it once row 2 has a value.

**Output accuracy, ± 4 % (± 200 mV).** The reference assumed is
[`sg13g2-bandgap` at `26d5bf6`](https://github.com/2AMLogic/sg13g2-bandgap/blob/26d5bf69c3027cfa325285f8c195fdd89db9a2cb/README.md):
1.050 V, ± 16 % (3σ) untrimmed. Its ± 0.5 % trimmed line is measured **not
met**; the reported figure is about ± 2.6 % (3σ, −40 to 125 °C). So:

- untrimmed, ± 4 % is impossible;
- trimmed, ± 2.6 % (130 mV) leaves 1.4 % (70 mV), added linearly, for divider
  mismatch, comparator offset, and load and line regulation.

Row 2 therefore assumes a one-point trim. Whether 70 mV is enough is for #6.

**Efficiency.** Counting a bottom-plate parasitic of fraction α of the flying
capacitance, switched at the clock swing V_ck, adds α × (f × C) × V_ck to the
input current. At the lower-bound f × C of 8.8 mS, V_ck = 3.0 V, 3.3 V in and
10 mA out:

| α | Ceiling |
|---|---|
| 0 | 75.8 % |
| 1 % (illustrative) | 74.8 % |
| 3.13 % (extracted, bottom plate) | 72.8 % |
| 3.72 % (extracted, both plates) | 72.2 % |
| 5 % (illustrative) | 71.1 % |

The extracted ratios are from
[`plate_parasitics.spice`](../../layout/mim_parasitics/plate_parasitics.spice):
0.031274 bottom and 0.005883 top, for one 50 × 50 µm unit with a `Metal4` route
under part of it. They are estimates, not an upper bound, and the file says the
top value is overstated. Counting the top plate like the bottom one is a
simplification. So the ceiling at 3.3 V is about 72.8 %, or 72.2 % with both
plates. Driver, gate-charge, control and switch losses are not included, and a
real f × C is larger. The sibling's 60 % is not shown to be reachable here, so
the row stays `OPEN`.

**Ripple.** Depends on whether the loop skips pulses, changes frequency or
shunts. `OPEN`, #6.

**Startup, ≤ 50 µs into 1 nF.** Charging 1 nF to 5.2 V in 50 µs takes about
0.1 mA on average, 1 % of the load current, which leaves room for a slow ramp.
This does not extend to the 100 nF that the ripple row's sibling value assumes:
that needs about 10 mA, the whole load budget.

**Shutdown current, ≤ 1 µA at 27 °C.** The HV off-current maximum is
10 pA/µm (NMOS) and 3.2 pA/µm (PMOS) at 3.3 V (PS p. 9, A.c2 p. 22), so 1 µA
allows on the order of 10⁵ µm of off NMOS width. No hot value is published.

**Output state in shutdown.** A plain doubler connects `VIN` to `VOUT` through
body diodes. The proposed state is disconnected in both directions and
discharged. A disconnected, floating output was the alternative; it leaves an
undefined voltage on a node whose neighbours have no published limit. Driving
`VOUT` from outside while the block is off is not supported. The discharge path
itself starts with up to 5.2 V across it and will likely need stacked devices.

**Area.** Only the flying-capacitor lower bound is known. `OPEN`, #12.

## Stress limits

The table in the target spec takes an operating limit only where the process
specification states one, which is `VGS`. It says 3.3 V "Maximum" at **27 °C**
for HV devices and 1.65 V at **125 °C** for LV. Neither statement is extended
to other temperatures. A result at another temperature that is inside the
number is reported as `OFF_TEMPERATURE`, which makes the report `INCOMPLETE`,
not a pass; over the number it fails. The sources for every pair are in
[DR-0002](DR-0002-stress-limits.md).

**The model cards disagree.** `sg13g2_moshv_parm.lib` in v0.3.0 sets
`VGS_MAX`, `VGD_MAX`, `VGB_MAX`, `VDS_MAX` = 3.0 V and `VDB_MAX`, `VSB_MAX` =
1.6 V. PSP103 only prints a warning from them, only when compiled with its
safe-area check and with `SWSOA` > 0 (the model files set 0). No document found
explains them. The proposal does **not** adopt them as limits: the 3.0 V gate
value contradicts the specification's 3.3 V. The LV card
(`sg13g2_moslv_parm.lib`) sets all six pairs to 1.6 V in every block, while the
HV card splits them 3.0 / 1.6 V. The inference is that the HV body pairs
(`VDB`, `VSB`) were left at the LV template's value. It is an inference, not a
documented fact, and the EE review should check it. DR-0002 proposes that the
report flag HV peaks above 3.0 V on `VGS`, `VGD`, `VGB` and `VDS`, and above
1.6 V on `VDB` and `VSB`; that flag is not yet in force. If the thresholds are
real ratings, 5.0 V becomes much harder and rows 2 and 8 must be revisited.

**The model-file headers state a drain-source voltage.** Line 52 of
`sg13g2_moshv_parm.lib` reads "Maximum drain-source voltage: 3.3", and the same
line of the LV file reads 1.5. The proposal reads these as the voltage class of
the characterised device, **not** as an operating limit: the header gives no
unit, temperature or lifetime basis, and the process specification states no
`VDS` operating limit. So `VDS` stays `OPEN`, as in DR-0002. This too is a
judgement for the EE review. If 3.3 V does bind, no single HV device may
hold off 5.0 V: the shutdown discharge path, and every other device that sees
`VOUT` drain to source, must be stacked.

## Consequences

- Nothing can report a full stress pass while any pair is `OPEN`. Before
  tape-out each such pair needs a sourced limit or an explicit, reviewed risk
  acceptance (DR-0002).
- This record does not ratify the checker's limits table
  ([`soa_limits.json`](../../sim/harness/soa_limits.json)).
- Rows 2–7, 9 and 10 need further records.

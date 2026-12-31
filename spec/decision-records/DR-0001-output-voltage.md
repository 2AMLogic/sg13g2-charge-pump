# DR-0001: Output voltage and the first target specification

**Status: proposed**
**Date:** 2026-12-28
**Issue:** #1
**Changes:** creates [`../target-spec.md`](../target-spec.md).
**Reviews needed:** EE and market (it sets spec rows).

The targets below use calculations and existing simulation records. Qualifying
the complete pump is tracked in #34.

## Decision

1. Propose **3.3 V ± 10 % in, 5.00 V ± 4 % out, ≥ 10 mA continuous** as the
   design target for a fixed input rail.
2. Keep the output conditional on closed-loop regulation at 0 and 10 mA over
   the full grid, transient stress results (#34), and a disposition of the
   unresolved limits in [DR-0002](DR-0002-stress-limits.md).
3. Submit only row 8 (HV gate stress) for ratification. Row 1 is a proposed
   input and die-temperature test window until the pump operates over all 45
   points with its own clock supply and gate drive. Row 3 needs a confirmed
   load and a qualified row 2.
4. If the closed-loop pump cannot meet 5.0 V within the stress limits, propose
   the highest output that meets those limits in a new record.

## Evidence for the input and output targets

The smoke deck runs at TT and 27 °C with the gate-to-source magnitude set to
0.3 × `VIN`. A ground-referenced gate driven to 3.63 V would exceed 3.3 V by
0.33 V. Qualifying that supply requires the actual pump gate waveforms,
including startup and shutdown. [Smoke deck](../../sim/smoke/testbench/smoke.spice)

The topology study reached an unregulated mean of at least 5.515 V at 10 mA
over five test points with a limited ideal clock rail. The resulting stress
reports were `INCOMPLETE`. The later clock study used device-level clock drivers
at one of 45 points (TT, 27 °C, 3.3 V) with an ideal rail and an open-loop pump.
[Topology study](https://github.com/2AMLogic/sg13g2-charge-pump/blob/79dc7fbf6170135fda637b1d493dd69329ff5193/design/topology-selection.md)
and [clock study](https://github.com/2AMLogic/sg13g2-charge-pump/blob/3126cac7b25d5624a769c485ec217fe72bdf0c0b/sim/clock/records/20261229-233313-4118cdf.md)

Both sizing finalists exceeded 3.3 V on an NMOS gate-to-source pair at some grid
points with an ideal clock rail of at most 3.0 V. The peaks occurred during
startup and no load, which the full pump must repeat with its own gate drive.
[Sizing study](https://github.com/2AMLogic/sg13g2-charge-pump/blob/0cad5d936337da8db68e9aa71905c1e2680f6ae3/design/doubler-sizing.md)

## Outputs compared

Both options are compared with the same load: a passive off-chip load, so that
the load puts no gate on `VOUT`. A consumer that drives a ground-referenced
gate directly from `VOUT` is a different case. It rules out A (no SG13G2 gate
is rated for 5 V) and limits B to about 3.17 V ± 4 % (3.3 V / 1.04).

### A: 3.3 V in, 5.0 V out

- **Stages.** One cross-coupled doubler. Ideal unloaded output is `VIN` plus the
  clock swing: 5.94 V at 2.97 V with the swing equal to `VIN`.
- **Gates.** The ideal doubler suggests that limiting the clock swing can
  limit switch gate stress. The sizing result above shows that transient gate
  stress can exceed the rail voltage, so row 8 must be checked at each device.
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
- **Stress.** Lower node voltages than A. `VOUT` can reach 3.43 V, which is
  above the 3.3 V gate figure, but a rail voltage alone does not show that any
  internal device exceeds it: that depends on each gate's drive and source. As
  for A, the gate-to-source waveform of every device must be checked through
  the whole transient. B has not been simulated.

### Why A

B changes the input rail the block is meant to run from, needs about nine times
the flying capacitance and a harder switch drive, has a lower efficiency
ceiling. Its real advantage is that no node needs to sit near 5 V. A's weakness is exactly that,
which is why row 2 is conditional.

For the market review: A keeps the sibling blocks' output, but SG13G2 has no
5 V transistor to load it with. If no user needs 5 V from an SG13G2 die, the
right answer may be a lower output from 3.3 V, and this record should be sent
back.

## Other rows

**Load current, ≥ 10 mA.** Carried from the `sky130-charge-pump` and
`gf180-charge-pump` drafts. One candidate use is continuous 5 V excitation of
an off-chip resistive sensor bridge. A bridge with four 560 Ω ± 1 % arms has
an excitation resistance of at least 554.4 Ω and draws at most 9.38 mA at
5.20 V, assuming a high-impedance sense input. The 10 mA target covers that
example for the entire time the pump is enabled. #34 must confirm the load
profile and its excitation requirement before this becomes a product claim.

**Output accuracy, ± 4 % (± 200 mV).** The reference assumed is
[`sg13g2-bandgap` at `26d5bf6`](https://github.com/2AMLogic/sg13g2-bandgap/blob/26d5bf69c3027cfa325285f8c195fdd89db9a2cb/README.md):
1.050 V, ± 16 % (3σ) untrimmed. Its ± 0.5 % trimmed line is measured **not
met**; the reported figure is about ± 2.6 % (3σ, −40 to 125 °C). So:

- untrimmed, ± 4 % is impossible;
- trimmed, ± 2.6 % (130 mV) leaves 1.4 % (70 mV), added linearly, for divider
  mismatch, comparator offset, and load and line regulation.

Row 2 therefore assumes a one-point trim. #34 checks whether 70 mV is enough.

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
plates. Driver, gate-charge, control and switch losses are extra.
The proposed 60 % floor at 3.3 V comes from the sibling draft. For a 5.00 V
output it budgets about 12.6 mA input at 5 mA load and 25.3 mA input at 10 mA.
After the ideal doubler draw plus 0.83 mA of bottom-plate current in this
estimate, that leaves approximately 1.8 and 4.4 mA, respectively, for other
losses. The non-overlapping clock study estimated 20.6 % at 10 mA with the
extracted plate parasitic, an open-loop output and an ideal rail. The target
therefore requires a different loss budget from the current prototype and
whole-block verification at both loads (#34).

**Ripple, ≤ 60 mVpp at 10 mA.** The sibling figure is a proposed budget for
100 nF effective external capacitance. At that capacitance the load alone
discharges the output by 60 mV in 600 ns without recharge. Finite ESR and other
voltage excursions consume part of that budget. The proposed ESR range
(0–0.10 Ω) is a test condition. Measure the regulated waveform through complete
regulation cycles, including gaps from skipped pulses if the loop uses them
(#34).

**Startup, ≤ 50 µs into 1 nF.** Charging 1 nF to 4.80 V in 50 µs takes 96 µA
on average with no load. The same time into 100 nF would require 9.6 mA. Keep
the 1 nF target and also report startup with the ripple capacitor and ESR from
row 4. That larger-capacitor time is open until #34 characterizes it.

**Shutdown current, ≤ 1 µA at 27 °C.** The HV off-current maximum is
10 pA/µm (NMOS) and 3.2 pA/µm (PMOS) at the foundry's 3.3 V drain-source
test bias (PS p. 9, A.c2 p. 22), so 1 µA allows on the order of 10⁵ µm of
off NMOS width at that bias. The block test uses 3.63 V input and includes all
bias branches. Report the 125 °C and 27 °C values together at those conditions
(#34).

**Output state in shutdown.** A plain doubler connects `VIN` to `VOUT` through
body diodes. The proposed state is disconnected in both directions and
discharged. A disconnected, floating output was the alternative; it leaves an
undefined voltage on a node whose neighbours have no published limit. The
sequencing study showed gate stress failures after loss of supply with a
charged output and when the discharge path was absent.
[Sequencing study](https://github.com/2AMLogic/sg13g2-charge-pump/blob/615586d409e9d7786f13f60e4bfe3655919f7739/design/topology-selection.md#shutdown-isolation-and-restart)

#34 measures the discharge from 5.20 V with the ripple capacitor, the residual
voltage, and leakage in both directions. It sets limits once there is a
discharge and isolation circuit and a known restart requirement. An off-state
isolation stimulus is a bench condition. The operating proposal calls for a
passive load on `VOUT`.

**Area.** The sizing finalists used 0.50 and 0.75 mm² of flying-capacitor plate
area alone, and both failed gate stress. The 0.065 mm² arithmetic floor for
option A cannot set a macro limit. The market review's 0.58 mm² GF180
comparison includes interface pads. #12 accounts for the complete SG13G2
macro with the boundary defined in row 10 once there is a selected design.

## Stress limits

The table in the target spec takes an operating limit only where the process
specification states one, which is `VGS`. It says 3.3 V "Maximum" at **27 °C**
for HV devices and 1.65 V at **125 °C** for LV. The project uses these numbers
as rejection thresholds across the grid. Above the threshold the check is
`FAIL`. Within the threshold away from the stated temperature the check is
`OFF_TEMPERATURE`, and the report remains at least `INCOMPLETE`. The
specification writes `VGS ≤ …` without an absolute value; applying the number
to the magnitude in both directions is the project's reading. The sources
for every pair are in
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
  acceptance (DR-0002). [#40](https://github.com/2AMLogic/sg13g2-charge-pump/issues/40) tracks these and the other-temperature entries.
- This record does not ratify the checker's limits table
  ([`soa_limits.json`](../../sim/harness/soa_limits.json)).
- Rows 1–7, 9 and 10 need further records.

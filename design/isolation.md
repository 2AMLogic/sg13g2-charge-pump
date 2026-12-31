# Input isolation and output discharge

The [regulated doubler](regulation.md) now disconnects its pump switches from
`VIN` and discharges `VOUT` when `EN` falls or the supply is lost. The circuit
is [`regulated/protection.spice`](regulated/protection.spice); the pump with
its isolated input is [`regulated/pump.spice`](regulated/pump.spice). Issue #36.

**Status:** on the runs below, all 116 required runs complete with zero
`FAIL`. Verdicts stay `INCOMPLETE` (`OPEN` and `OFF_TEMPERATURE`), and three
corner points are not the full grid (#37). Numerical limits are proposals for #38.

## Why the input needs a series switch

With the supply driven to 0 V, the cross-coupled NMOS pair conducts a charged
flying node into the grounded input. The other flying node stays at the output
voltage, which puts about 4.9 V across HV gates. No output discharge is fast
enough to prevent this: the supply falls in 10 ns and the output holds 10 nF.

## Circuit

| Part | Devices | Job |
|---|---|---|
| Series isolator | `XMiso`, HV PMOS, 10,000 µm | Feeds only the pump switches. Source and body are on the pump side (`vpump`), so the body diode cannot conduct back into `VIN`. |
| Isolator drive | `XNonEn`, `XNonVin`, `Rgs` 500 kΩ, `Rgon` 100 kΩ | Pulls the gate to 1/6 of `vpump` only while `EN` is high and `uvok` is high. |
| Undervoltage comparator | `XUsense`/`XUref` pair, `XUload`/`XUmir`, `Rsense1/2` 1.1/0.9 MΩ, `Ruo1/2`, `XUfoot` | Compares 0.45·`VIN` with the trimmed reference (trip near 2.33 V). Off while `EN` is low; `uvok` is then held low. |
| Held rail | `XDhold` (diode-connected HV PMOS), `XChold` (60 MiM units, about 225 pF) | Keeps a copy of `VIN` (less one forward drop) after the supply goes. |
| Fast turn-off | `XMoff`, HV PMOS, 2,000 µm | Source on the held rail, gate on `VIN`. A fast fall turns it on and it lifts the isolator gate. |
| Slow turn-off | `XMoff2`, HV PMOS, 20 µm; `XUinv`, `XNng`, `XNngEn` | With `EN` high and `uvok` low, lifts the isolator gate to the held rail. |
| Output discharge | `XMdis`, HV NMOS, 80 µm; `Rdg` 1 MΩ, `Rdg2` 6 MΩ; `XNdisEn`, `XNdisVin` | Gate at 6/7 of the held rail unless `EN` and `uvok` are both high. |
| Follower reset | `XReset2`, HV NMOS | Holds the clock-rail follower gate low whenever discharge is on, after the clock rail itself has drained. |

The clock rail, drivers and control stay on `VIN` ahead of the isolator. No
clock, timer or sustained `VIN` is needed to disconnect or discharge.

A single NMOS threshold on `VIN`/2 was tried first. It left the isolator on
during a slow unloaded sag and reached 3.338 V `VGS` (record
[`20261231-093544-b4cf87e`](../sim/isolation/records/20261231-093544-b4cf87e.md)).

### Body diodes and wells

- `XMiso`: n-well on `vpump`. `VIN` can forward-bias the drain junction and
  charge `vpump` to below `VIN`. With the pump NMOS gates low this does not
  reach the output. In the other direction the junction is reverse-biased.
- `XDhold`, `XMoff`, `XMoff2`: n-wells on the held rail. `XDhold`'s source
  junction charges the rail and is forward-biased by design.
- `XMdis`, `XReset2` and the added NMOS: bodies on the substrate.
- The pump's PMOS body diodes still tie each flying node to at most one diode
  drop above `VOUT`, so the flying nodes follow the output down.

## Setups

All runs use the real drivers, a 10 nF output capacitor with 0.05 Ω ESR (ideal
value, no derating or tolerance) and no ideal discharge switch. `VIN` rises in
0.25 µs, `EN` rises to 2.5 V over 0.30–0.35 µs, outputs and flying nodes start
at 0 V, and the pump runs until the event at 8 µs. Loaded variants sink 10 mA
from 6 µs (the sink stops below 1 V). The output voltage at each event and
the node states at restart and clock resumption are in the record.

| Case | Stimulus |
|---|---|
| `disable`, `current` | `EN` falls in 10 ns; `VIN` stays. |
| `vin_zero`, `long_off` | `VIN` falls in 10 ns, `EN` stays high; observed to 14 and 100 µs. |
| `abrupt` | `VIN` and `EN` fall in 10 ns. |
| `vin_slow` | `VIN` falls linearly over 5 µs. |
| `vin_disc`, `disc_restart` | The feed opens in 1 ns (1 nF on the `VIN` node, off resistance 1 TΩ, no backfeed); `disc_restart` recloses it at 40 µs, after discharge. |
| `restart`, `restart_en_held`, `restart_fast` | 10 ns fall, then `VIN` returns after 40 ns (200 ns ramp, or 2 ns for `restart_fast`) with the output still charged. `restart` also cycles `EN`. |
| `reenable` | `EN` low for 0.5 µs, then high again. |
| `clk_high`, `clkb_high` | One phase forced high at 8 µs (clock stopped), `VIN` falls at 10 µs. |
| `fast_ramp` | `VIN` rises in 2 ns with outputs discharged (baseline). |
| `early_fall` | `VIN` falls at 2 µs, during startup. |
| `leak_in_out` | After disable, `out` held at 0 V by a source. |
| `leak_out_in` | `out` held at 5 V by a source from 7.9 µs; `VIN` and `EN` fall at 8 µs. |

On the disconnected node the only bench load is the reference model's 20 µA
(while `EN` is high) plus the circuit itself.

## Results

Record [`20261231-111624-607b1a6`](../sim/isolation/records/20261231-111624-607b1a6.md)
is the current circuit: 117 runs submitted, 117 completed.

- **Stress.** No `FAIL` on the 116 required runs, including the two #35
  sequences (`held_out_cold` is the one non-required run). The largest MOS |`VGS`| is 3.113 V (`xmp1`,
  `clk_high_noload_tt27`), against 3.3 V. The unloaded disconnect at ff, −40 °C
  now peaks at 2.952 V. The published HV bound is for 27 °C; the −40 and
  125 °C values are `OFF_TEMPERATURE`, not passes.
- **Regulation.** Nominal 5.0024 / 4.9743 / 5.0024 V (no load, 10 mA,
  released) and hot 5.0272 / 4.9948 / 5.0272 V, matching #35.
- **Disabled branches, 82–84 µs.** Nominal: every branch is below 1 nA and the
  DC paths are below 1 %. Hot: `vpass` is 1.95 nA (1.96 nA in #35 without
  protection) and `venable` is 1.02 nA (0.02 nA in #35). The hot screen in #35
  did not apply the 1 nA criterion. The mean `venable` current is at most 0.007 nA at
  190–200 µs in the `current` runs. The record gives 1 µs bins from 76 µs.
- **Junction screen** (exploratory, `OPEN`). The largest excursions are
  `XDhold` source-body 2.92 V on the 2 ns supply rise, `XMoff`/`XMoff2`
  1.34 V and `XMiso` 1.07 V on reconnection. The `XDhold` value needs a
  parasitic bipolar and latch-up review at layout; neither is modeled.

### Proposed limits (for #38; not ratified)

| Quantity | Measured | Conditions | Proposed |
|---|---|---|---|
| Discharge to ≤ 0.1 V after disable | ≤ 4.84 µs | From 4.77–5.11 V, 10 nF, 18 PVT points plus loaded corners | ≤ 10 µs |
| Residual output | ≤ 3.8 mV at 5–6 µs after `EN` falls; ≤ 17 µV at 182–192 µs | As above | ≤ 10 mV from 10 µs |
| Isolation leakage, in→out | ≤ 0.073 µA | `VIN` 3.30/3.63 V, `out` 0 V, mean over 25–30 µs | ≤ 0.5 µA |
| Isolation leakage, out→in (reaching `VIN`) | magnitude ≤ 0.068 µA | `VIN` 0 V, `out` 5 V forced, mean over 25–30 µs | ≤ 0.5 µA |
| Disabled supply current | 2.24–2.89 µA | `EN` 0 V, no load, `out` discharged, 190–200 µs, 27/125 °C table in the record | ≤ 1 µA (row 7a). **Not met** |
| Discharge path peak | ≤ 34.2 mA | During the disable transient | ≤ 50 mA |

**Against the [target spec](../spec/target-spec.md):**

- Row 7a (`proposed`) asks for ≤ 1 µA from `VIN` at 27 °C. This circuit draws
  up to 2.77 µA at 27 °C, so it **does not meet the row**, and no looser limit
  is proposed here. The current is almost all in ideal resistor strings: the
  2 MΩ `VIN` sense divider and the two 7 MΩ strings on the held rail. Raising
  them slows the discharge gate and the comparator, which has not been
  simulated. Row 7a also asks for all five MOS corners; `fs` and `sf` are not run.
- Row 7b (`proposed`) asks for disable from 5.20 V. These runs start from the
  regulated 4.77–5.11 V.
- Row 8 (ratified, |`VGS`| ≤ 3.3 V): no exceedance on the required runs, at
  three of the 45 grid points.

The discharge current of an externally held output is separate from leakage:
`XMdis` sinks 16–32 mA from the 5 V source in the `leak_out_in` runs.

Solver settings for the isolation decks are `gear`, `itl4=100`, `reltol=3e-4`
and a 0.5 ns maximum step (2 ns for `current`). The default `reltol` aborted
with "timestep too small" on stopped-clock decks. The #35 regulation decks
keep their own settings.

## What the block does not cover

- **A voltage forced onto `VOUT` of a block that was never powered.** The held
  rail is empty, so the discharge device is off and the pump latches with more
  than 3.3 V across three gates (`held_out_cold`: 5.2 V, `FAIL`). The same
  must be expected once the held rail has leaked away while an external source
  still drives `VOUT`. The longest span simulated is 92 µs after supply loss.
  `VOUT` must not be driven while the block is unpowered.
- **An external source holding `VOUT` up.** While the held rail lasts, the
  discharge device sinks current from that source, limited only by the device.
- **A reference that collapses early.** The comparator relies on the trimmed
  reference staying near 1.05 V until `VIN` is below the trip. A reference that
  falls below 0.45·`VIN` reads as "`VIN` OK" and defeats the slow-sag trip. The
  bench reference is a model; a real one must be checked against this.
- **Brownout behaviour.** The comparator has no hysteresis. A supply that
  hovers near the trip, or a source with impedance, has not been simulated.
- `XMdis` sees the full output across drain and gate while the pump runs. No
  `VGD` or `VDS` bound is published, so this stays `OPEN`.

## Remaining ideal elements and gaps

- All resistors are ideal, with zero tolerance: `Rgs`, `Rgon`, `Rsense1/2`,
  `Rutail`, `Ruo1/2`, `Ruvn`/`Ruvn2`, `Rng`/`Rng2`, `Rdg`, `Rdg2`. The trip
  point, disabled current and discharge gate level depend on them. So do the
  resistors and reference model listed in
  [regulation.md](regulation.md#circuit-and-assumptions).
- `VIN`, `EN`, the load sink, the output capacitor, the feed switch, its node
  capacitance and the stopped-phase override are bench elements.
- No layout, interconnect parasitics, latch-up or parasitic bipolar model.
  Discharge current density is not assessed. Device mismatch is not simulated.
- Stress verdicts stay `INCOMPLETE`: see
  [DR-0002](../spec/decision-records/DR-0002-stress-limits.md).

Records [`20261231-074520-2e7084c`](../sim/isolation/records/20261231-074520-2e7084c.md)
and [`20261231-093544-b4cf87e`](../sim/isolation/records/20261231-093544-b4cf87e.md)
are **superseded** by the record above: the first exceeded 3.3 V on the
discharge gate, the second failed the unloaded disconnect.

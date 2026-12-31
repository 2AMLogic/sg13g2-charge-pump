# Input isolation and output discharge

The [regulated doubler](regulation.md) now disconnects its pump switches from
`VIN` and discharges `VOUT` when `EN` falls or the supply is lost. The circuit
is [`regulated/protection.spice`](regulated/protection.spice); the pump with
its isolated input is [`regulated/pump.spice`](regulated/pump.spice). Issue #36.

The [results](#results) report coverage of the isolation study. The full PVT
and capacitor grid belongs to #37. Numerical limits are proposals for #38.

## Why the input needs a series switch

With the supply driven to 0 V, the cross-coupled NMOS pair conducts a charged
flying node into the grounded input. The other flying node stays at the output
voltage, which puts about 4.9 V across HV gates. No output discharge is fast
enough to prevent this: the supply falls in 10 ns and the output holds 10 nF.

## Circuit

| Part | Devices | Job |
|---|---|---|
| Series isolator | `XMiso`, HV PMOS, 10,000 µm | Feeds only the pump switches. Source and body are on the pump side (`vpump`), so the body diode cannot conduct back into `VIN`. |
| Isolator drive | `XNonEn`, `XNonVin`, `Rgs` 500 kΩ, `Rgon` 220 kΩ | Pulls the gate to about 31% of `vpump` while `EN` and `uvok` are high. The higher starting level reduces the swing needed to open the switch. |
| Undervoltage comparator | `XUsense`/`XUref` pair, `XUload`/`XUmir`, `Rsense1/2` 1.1/0.9 MΩ, `Ruo1/2`, `XUfoot` | Compares 0.45·`VIN` with the trimmed reference (trip near 2.33 V). Off while `EN` is low; `uvok` is then held low. |
| Held rail | `XDhold` (HV PMOS with its gate on the compensated divider), `XChold` (100 MiM units, about 375 pF) | Charges through the PMOS source junction and holds charge after the supply falls. |
| Fast turn-off | `XMoff`, HV PMOS, 6,500 µm, with the compensated VIN–hold divider | Lifts the isolator gate from the held rail as VIN falls. |
| Slow turn-off | `XMoff2`, HV PMOS, 20 µm; `XUinv`, `XNng`, `XNngEn` | With `EN` high and `uvok` low, lifts the isolator gate to the held rail. |
| Output discharge | `XMdis`, HV NMOS, 80 µm; `Rdg` 1 MΩ, `Rdg2` 6 MΩ; `XNdisEn`, `XNdisVin` | Gate at 6/7 of the held rail unless `EN` and `uvok` are both high. |
| Follower reset | `XReset2`, HV NMOS | Holds the clock-rail follower gate low whenever discharge is on, after the clock rail itself has drained. |

The clock rail, drivers and control stay on `VIN` ahead of the isolator. No
clock, timer or sustained `VIN` is needed to disconnect or discharge.

The previous gate drive let the pump input follow a falling supply while a
flying node remained near the charged output. The stronger held-rail pull-up
and the higher on-state isolator gate voltage shorten this interval. The
undervoltage comparator uses a 15 kΩ tail resistor and a 100/400 kΩ output
divider to release the gate pull-down sooner. The two held-rail PMOS gates
sit at opposite taps of a 2.4/7.2/2.4 MΩ divider. The 15/5/15 MiM units across
those resistors retain the nominal 80% differential scaling during a rapid
fall. Device capacitance affects the transient ratios, which are scored at
the gates. The UV-controlled transistor sits next to each moving protection
gate, with the EN-controlled device at ground, to reduce capacitive current
into the external EN pin.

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
| `vin_phase_*` | 25 ns VIN falls at three solver steps and multiple clock phases at ff, 27 °C, typical MiM, 2.97 V and no load. The record gives the phase voltages immediately before each edge. |
| `after_disable_fall` | EN falls at 8 µs. After 192 µs of shutdown at 3.63 V, ff, typical MiM and 125 °C, VIN falls to ground in 10 ns. |
| `vin_zero`, `long_off` | `VIN` falls in 10 ns, `EN` stays high; observed to 14 and 100 µs. |
| `abrupt` | `VIN` and `EN` fall in 10 ns. |
| `vin_slow` | `VIN` falls linearly over 5 µs. |
| `vin_disc`, `disc_restart` | The feed opens in 1 ns (1 nF on the `VIN` node, off resistance 1 TΩ, no backfeed); `disc_restart` recloses it at 40 µs, after discharge. |
| `restart`, `restart_en_held`, `restart_fast` | 10 ns fall, then `VIN` returns after 40 ns (200 ns ramp, or 2 ns for `restart_fast`) with the output still charged. `restart` also cycles `EN`. |
| `reenable` | `EN` low for 0.5 µs, then high again. |
| `clk_high`, `clkb_high` | One phase forced high at 8 µs (clock stopped), `VIN` falls at 10 µs. |
| `fast_ramp` | `VIN` rises in 2 ns with outputs discharged (baseline). |
| `early_fall` | `VIN` falls at 2 µs, during startup. |
| `leak_in_out_long` | After disable, the 0 V output clamp connects at 16 µs. Current into the clamp and branch currents are recorded at 25–30, 90–100, 480–490 and 490–500 µs. |
| `leak_out_in` | `out` held at 5 V by a source from 7.9 µs; `VIN` and `EN` fall at 8 µs. |

On the disconnected node the only bench load is the reference model's 20 µA
(while `EN` is high) plus the circuit itself.

## Results

The compensated held-rail circuit awaits the complete batch study. The
[partial local replay](../sim/isolation/records/20261231-120145-0131073.md)
at `d896824` scored 53 of 123 planned traces with ngspice 47 and
IHP-Open-PDK 0.3.0. The missing cases include all 18 disabled-current points,
all six slow supply falls, both stopped-phase families, and all six
disconnect/restart runs. Its scored fault traces stayed within the 3.3 V
screen and retain `OPEN` and `OFF_TEMPERATURE` device checks where applicable.

- **Charged-output supply fall.** The maximum |VGS| across the 5 scored 25 ns fall cases was 3.248 V at ff, 27 °C and 2.97 V.
- **VIN removed after shutdown.** At ff, 125 °C and 3.63 V, `XDhold` reached 2.719 V and `XMoff` reached 2.170 V. Both retain `OFF_TEMPERATURE`.
- **Nominal regulation.** Mean VOUT was 5.0024 / 4.9744 / 5.0024 V at no load, 10 mA and load release.
- **Hot regulation.** Mean VOUT was 5.0272 / 4.9948 / 5.0272 V at no load, 10 mA and load release.
  In the 82–84 µs window, `venable` peaked at 0.071 nA and `vpass` peaked at 1.946 nA. The hot screen flags the `vpass` exceedance, which was 1.96 nA in #35 before isolation was added.
- **Nominal no-load restart.** The first confirmed phase rise was at 8.424 µs with EN = 2.5 V and oscillator enable at 1.877 V. VOUT, A and B were 4.816, 4.286 and 4.048 V.

The recorder verifies the generated deck against the report and unit
completion, verifies the waveform digest against the unit completion,
and checks for sample gaps before any measurement. Both #35 runs have
whole-trace and 76–84 µs per-device rows in the companion TSV. The
oscillator resumption check requires a clock rail of at least 1 V, external
EN of at least 2 V, an asserted ring enable, and a rising transition on
each phase in the same enabled burst.

### Proposed limits for #38

| Quantity | Replay measurement | Conditions | Proposed |
|---|---|---|---|
| Discharge to ≤ 0.1 V after disable | 1.68–3.64 µs (six disable traces) | 10 nF, 0.05 Ω ESR | ≤ 10 µs |
| Residual output | 0.10–4.50 mV (peak over 13–14 µs, six disable traces) | Same load and capacitor conditions | ≤ 10 mV from 10 µs |
| Isolation leakage, in→out | 0.053–0.065 µA (settled, 3 corners) | VIN driven, output clamped to 0 V, 490–500 µs | ≤ 0.5 µA |
| Isolation leakage, out→in | 0.579–4.804 µA (some windows still drifting, 3 corners) | VIN clamped to 0 V, external 5 V source on the output during the off interval, 27.5–30 µs | ≤ 0.5 µA, OPEN |
| Disabled supply current | Unscored in this replay | EN = 0 V, no load, output discharged, 190–200 µs | ≤ 1 µA at 27 °C (row 7a, proposed) |
| Discharge path peak | 18.51–33.45 mA (six disable traces) | During the disable transient | ≤ 50 mA |

The forward leakage measurement uses the output clamp current. The record
shows the isolator, discharge path, feedback branch and external capacitor
currents so the early stored-charge contribution remains visible. The
reverse test reports current reaching the grounded input source during the
off interval, including the held-rail circuit. The external 5 V source also
supplies discharge current through `XMdis`. The record gives this current
separately.

Rows 7a and 7b of the [target spec](../spec/target-spec.md) remain proposed.
Row 7a requires the full set of MOS corners at 27 °C. Row 7b calls for
disable from 5.20 V, while these runs start from the circuit's regulated
output. The ratified 3.3 V gate-stress screen applies at every tested
temperature. Model-dependent verdicts retain the temperature qualification.

The isolation decks use `gear`, `itl4=100` and `reltol=3e-4`, with maximum
steps of 0.5 ns for the usual fault runs and 2 ns for the long current and
forward leakage runs. The original default `reltol` aborted on stopped-clock
decks. The #35 regulation sequences keep their solver settings.

## Reproduce

On a batch-submit host with the pinned PDK, generate and run all three requests.

```sh
set -eu
work=$(mktemp -d)
python3 sim/isolation/shutdown.py build "$work"
for job in faults long current; do
    klt sim "$work/request-$job.json" --backend batch -o "$work/out-$job" \
        --wait-for-capacity 600 --report-out "$work/out-$job/report.json"
done
python3 sim/isolation/shutdown.py record "$work"
```

Recording requires a scored trace for every planned run. Use `record --partial`
to explicitly save diagnostic evidence when traces are missing or invalid.

For a local diagnostic replay, build in a fresh directory with
`python3 sim/isolation/shutdown.py build <workdir> --local`. Run the generated
requests via `klt sim --backend local-parallel`, with the same `PDK_ROOT` and
each report written to its `out-<job>/report.json`. Run
`python3 sim/isolation/shutdown.py record <workdir> --local --partial` to
verify, score and mark incomplete coverage in the record.

## What the block does not cover

- **A voltage forced onto `VOUT` of a block that was never powered.** The held
  rail is empty, so the discharge device is off. The
  [pre-review record](../sim/isolation/records/20261231-111624-607b1a6.md)
  measured more than 3.3 V across three gates in this condition. The
  `held_out_cold` trace for the compensated held-rail circuit is unscored.
  The same condition can arise once the held rail leaks away while an external
  source drives `VOUT`.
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
  `Rutail`, `Ruo1/2`, `RholdVin/Mid/Rail`, `Ruvn`/`Ruvn2`, `Rng`/`Rng2`, `Rdg`, `Rdg2`. The trip
  point, disabled current and discharge gate level depend on them. So do the
  resistors and reference model listed in
  [regulation.md](regulation.md#circuit-and-assumptions).
- `VIN`, `EN`, the load sink, the output capacitor, the feed switch, its node
  capacitance and the stopped-phase override are bench elements.
- No layout, interconnect parasitics, latch-up or parasitic bipolar model.
  Discharge current density is not assessed. Device mismatch is not simulated.
- Stress verdicts stay `INCOMPLETE`: see
  [DR-0002](../spec/decision-records/DR-0002-stress-limits.md).

The earlier records remain available as evidence for their circuit
revisions. The
[first isolation record](../sim/isolation/records/20261231-074520-2e7084c.md)
exceeded 3.3 V on the discharge gate. The
[second isolation record](../sim/isolation/records/20261231-093544-b4cf87e.md)
failed the unloaded disconnect. The
[pre-review record](../sim/isolation/records/20261231-111624-607b1a6.md)
predates the compensated held-rail gate drive, phase and disable-then-cut
regressions, verified output artifacts, and terminal leakage measurement.

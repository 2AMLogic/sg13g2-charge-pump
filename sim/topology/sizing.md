# Doubler sizing with ideal clocks

This exploratory study compares the cross-coupled doubler at the proposed
10 mA load. The output objective comes from the [topology study](../../design/topology-selection.md).
The spec proposal is [PR #13 at d1419b9](https://github.com/2AMLogic/sg13g2-charge-pump/pull/13).
The gates below are choices for this experiment. Ripple, efficiency and area
limits remain open.

## Sweep and controls

The nominal sweep crosses three total NMOS widths per device (500, 1000 and
1500 µm), three flying banks (50, 100 and 150 units per phase), and three
frequencies (25, 50 and 100 MHz) at typical MOS and MIM, 27 °C and 3.3 V.
PMOS width follows at 2.5× NMOS width. Both use parallel copies of the original
10 µm device at fixed NMOS/PMOS lengths of 0.6/0.5 µm. Each 50 × 50 µm MIM
unit adds about 3.758 pF at typical. The extracted estimate of both plate
shunts is multiplied by the same count as the flying capacitor. This estimate
is held at nominal interconnect across capacitor corners. Total flying **plate
area** is 2 × count × 2500 µm², excluding spacing, routing, switches and the
output capacitor. [Parasitic extraction](../../layout/mim_parasitics/plate_parasitics.spice)

The same batch also runs the five original 3.0 V-limit control decks. The
control deck and include hashes must match the [baseline record](records/20261229-074037-945ae83.md).
Each control compares both mean output voltages (no load and 10 mA) against
the full-precision reference at that corner, in its original time windows.
The reproduction tolerance is ±2 mV for each mean.

## Measurements and ranking

The rail is min(VIN, 3.0 V). Complementary ideal sources drive through 1 Ω
per phase with 0.5 ns edges. VIN ramps up in 200 ns. The clock amplitude then
ramps up over 1 µs. After at least 32 no-load periods at full clock the load
ramps on over 50 ns. The loaded interval spans at least 64 periods. The load
ramps off before clock soft stop, the ideal discharge switch ties output to
VIN through 200 Ω after the clocks stop, then VIN ramps down. The full stress
trace includes this sequence. Abnormal sequencing is covered by issue #19.

- Ripple is max(Vout) − min(Vout) over the last eight loaded periods, with an
  ideal 2 nF output capacitor, ESR 0 Ω, and the 10 mA current-source load.
  Means and charges use trapezoids on solver times with interpolated window
  boundaries. Drift is the difference between mean Vout in this window and
  in the preceding eight loaded periods. The drift limit is 1 mV absolute.
- At the output port, zero-volt probes independently meter the pump delivery,
  useful load, and auxiliary sinks (10 MΩ bleed and discharge path).
  Write B = Qpump − Qload − Qaux. The periodic charge residual |B|/Qload
  must be ≤1%. The KCL residual |B − Cout × ΔVout|/Qload must also be ≤1%.
  Both use the full eight-period window. Charge left on Cout is measured
  between endpoints at the same phase. The record retains all four charges.
- A phase current is the measured source-to-clock voltage drop across its
  1 Ω resistor divided by 1 Ω. Each phase draws Q+ = ∫max(i, 0) dt from the
  DC rail, with zero crossings interpolated. There is no energy credit for
  sinking current on a falling edge. Pclock = Vrail × ΣQ+/window duration.
  Pvin = mean(VIN × current delivered by Vvin), Pload = mean(Vout × Iload),
  and efficiency = Pload/(Pvin + Pclock). This prices clock charge at
  **the limited rail voltage**. Internal clock-driver, level-shifter,
  oscillator and regulator losses are excluded. The real rail supply and
  regulator will need separate input power measurements.
- The driver load for issue #6 gives each phase's average source current,
  maximum source and sink currents at 10 mA, and full-transient source and
  sink peaks. Its effective switched capacitance is Q+/(8 × Vrail).
  This includes charge delivered to the pump under load. The physical flying
  capacitor is sized separately above.
- The stress checker scores every device and terminal pair over all solver
  samples, including startup, load transitions and shutdown. The published
  HV gate-source limit applies at 27 °C. A within-bound gate result away
  from 27 °C is OFF_TEMPERATURE. A broken bound is FAIL. Unbounded pairs
  stay OPEN and an overall INCOMPLETE verdict can never certify a design.
- Rank electrically settled and charge-balanced points that sustain at least
  5.0 V across the loaded window, draw 10 mA within 0.1%, have efficiency
  in (0, 1], and have no device FAIL. The 5.0 V floor is an exploratory
  headroom screen. Rank by highest efficiency, then smaller flying plate
  area, lower ripple and point ID. Each excluded point records its reasons.
- After baseline reproduction and complete nominal scoring, run the top two
  eligible sizes (one if only one qualifies) across five MOS corners ×
  three temperatures (−40, 27, 125 °C) × three supplies (2.97, 3.3, 3.63 V).
  Repeat all 45 at MIM minimum (`cap_bcs`), typical and maximum (`cap_wcs`).
  Repeat each finalist's nominal point at half the maximum step. The nominal
  maximum step is the smaller of 0.125 ns and period/120. Report fine minus
  coarse efficiency, ripple and maximum |Vgs|. Among fully covered finalists
  meeting the screens throughout, propose the size with highest worst-corner
  efficiency, retaining the nominal order on ties.

## Batch workflow

On a batch-submit host select the pinned SG13G2 v0.3.0 PDK and set `work`
to a fresh scratch directory. Keep this working directory through collection.
From the repository root run the following in order.

```sh
set -eu
work=$(mktemp -d)
bench=sim/topology/sizing.py

run_group() {
    klt sim "$1/request.json" --backend batch -o "$1/out" \
        --wait-for-capacity 600 --report-out "$1/report.json"
}

python3 "$bench" build "$work"
run_group "$work/sweep"
python3 "$bench" corners "$work"
for group in "$work"/n*_cap_*; do run_group "$group"; done
python3 "$bench" record "$work"
```

Each corner request contains one size and one MIM section. Keep the batch
report in the request directory. If no shortlist was possible, `record` can
still preserve the completed sweep and its exclusions. A missing report fails
collection. A failed unit or missing or mismatched waveform appears as
unscored. A worker PDK stamp match and a pinned client are required for
scoring. The record includes input, deck, waveform and report hashes.
`record` appends a summary and machine-readable points under
`sim/topology/sizing-records/`. Use the summary and per-corner phase loads
for the design handoff after inspecting the timestep comparison.

# Oscillator, non-overlap and clock drivers (issue #6, first slice)

Circuit: [`clock/clock.spice`](clock/clock.spice). Bench:
[`../sim/clock/clock_bench.py`](../sim/clock/clock_bench.py). This is a study
result. It sets no spec row, picks no regulation method and ratifies no limit.

Evidence: [`../sim/clock/records/20261229-225233-d8dd4f3.md`](../sim/clock/records/20261229-225233-d8dd4f3.md),
**one corner of 45** (`tt`, 27 °C, `VIN` = 3.3 V), run locally. The 45-corner
batch run was refused for fleet capacity and has not run, so nothing below holds
"at every corner".

## The circuit

- Five-stage ring oscillator with 20 x 20 um MiM delay capacitors, gated by
  `en`.
- Each phase may rise only after the **other driver's output** has fallen (fed
  back through two inverters into a NOR). `en` low holds both phases low.
- Six tapered inverters per phase drive one flying side of the candidate
  doubler (about 376 pF).
- All devices are high-voltage, with L = 0.6 um (NMOS) and 0.5 um (PMOS).

Sizes are a first cut. Nothing is optimised.

## Non-overlap costs efficiency with this pump

At 10 mA, with the feedback in place and with it cut:

| | non-overlapping (the design) | complementary (control) |
|---|---|---|
| mean `out` at 10 mA | 5.536 V | 5.884 V |
| clock-rail current | 71.3 mA | 30.6 mA |
| current into the pump from `VIN` | 10.1 mA | 10.1 mA |
| efficiency (see below) | 20.6 % | 43.8 % |
| overlap time, 1.2 to 3.0 us | 0 | 28.0 ns |

The likely mechanism, **not isolated by a measurement**: in the cross-coupled
doubler, both clocks low puts both pumping nodes near `VIN` while `out` is
higher, so both PMOS switches conduct and return charge from `out`. A gap that
the drivers need in order not to overlap is then a loss in the pump. This
conflicts with issue #6's "the two clock phases do not overlap" and has to be
settled before the loop is designed. Options, none simulated: separate gate
drive for the PMOS switches, a shorter gap with smaller margin, or accepting
overlap with a measured cost.

Efficiency here is 10 mA x `out` over `VIN` x (pump + rail current). It assumes
a linear rail with no quiescent current, so a real rail does no better.

## Running the grid

```
python3 sim/clock/clock_bench.py build <workdir>
klt sim <workdir>/request.json -o <workdir>/out --wait-for-capacity 600 --report-out <workdir>/out/report.json
python3 sim/clock/clock_bench.py record <workdir>
```

## What is ideal, and what is missing

- **Ideal:** the 3.0 V clock rail and its soft start and stop, the `en` signal,
  the output capacitor, the load and the discharge switch. The rail's 3.0 V is
  therefore an input here, not a result: issue #6's clock-rail box stays open.
- **Missing:** the rail regulator, regulation method and loop, feedback divider,
  reference interface, `EN` control of any bias, shutdown-current measurement,
  level shifting of `en`, and xschem schematics.
- **The design does overlap during soft start.** Over the whole run both
  outputs are above 10 % of the rail for 125 ns in total, at rail voltages up to
  2.59 V, with the lower of the two never above 0.28 V. Zero overlap is shown
  only from 1.2 to 3.0 us (smallest gap 1.38 ns).
- With the 3.0 V rail the worst PMOS gate-source peak is 3.280 V (`xnorb.xp2`,
  at shutdown), 20 mV under the 3.3 V bound. The final driver output undershoots
  to -0.57 V, forward-biasing its NMOS drain junction (limit `OPEN`).
- The plate parasitic on the flying capacitors is an extracted estimate. No
  wiring parasitics. Stress verdicts are never a pass (see
  [`topology-selection.md`](topology-selection.md)).

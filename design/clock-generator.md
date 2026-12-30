# Oscillator, non-overlap and clock drivers (issue #6, first slice)

Circuit: [`clock/clock.spice`](clock/clock.spice). Bench:
[`../sim/clock/clock_bench.py`](../sim/clock/clock_bench.py). This is a study
result. It sets no spec row, picks no regulation method and ratifies no limit.

Both variants ran locally at **one corner of 45** (`tt`, 27 °C, `VIN` = 3.3 V).
Each deck recorded SG13G2 release 0.3.0. The full grid remains open after the
batch fleet declined the original request for capacity. [Simulation record](../sim/clock/records/20261229-233313-4118cdf.md)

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
| minimum signed gap, 1.2 to 3.0 us | 1.383 ns | −0.231 ns |
| overlap time, 1.2 to 3.0 us | 0 ns | 30.13 ns |
| overlap time, full transient | 124.07 ns | 167.15 ns |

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
- **All 124.07 ns of design overlap occurred during startup.** Both outputs
  exceeded 10 % of the rail and the 0.1 V floor. During overlap the rail reached
  2.59 V and the lower of the two outputs reached 0.277 V. From 1.2 to 3.0 us
  the smallest gap was 1.383 ns.
- With the 3.0 V rail the design's worst PMOS gate-source peak is 3.280 V
  (`xnorb.xp2`, at shutdown), 20 mV under the 3.3 V bound. The final driver output undershoots
  to -0.57 V, forward-biasing its NMOS drain junction (limit `OPEN`).
- The plate parasitic on the flying capacitors is an extracted estimate. No
  wiring parasitics. Stress verdicts are never a pass (see
  [`topology-selection.md`](topology-selection.md)).

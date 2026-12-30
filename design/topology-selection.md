# Topology comparison: stress and output with ideal clocks (issue #5)

Evidence: [`sim/topology/records/20261229-074037-945ae83.md`](../sim/topology/records/20261229-074037-945ae83.md)
and the `.json` beside it. Bench: [`sim/topology/`](../sim/topology/README.md).
This is a study result. It sets no spec row and ratifies no limit.

## Answer

Within this model, 5.0 V is reachable with no published limit broken.

- The cross-coupled doubler with its clock rail held at 3.3 V or below has no
  `FAIL` at any of the five corners. At 10 mA its **lowest corner mean** of
  `out` is **5.515 V** (clock limit 3.0 to 3.3 V; `ss`, -40 °C, `VIN` = 2.97 V).
  The lowest sample in that averaging window is 5.487 V.
- The highest `out` in a `FAIL`-free set is **6.675 V** (no load region,
  `VIN` = 3.63 V, clock limit 3.3 V). It is unregulated and is not a target.
- With the rail following `VIN` to 3.63 V the NMOS and PMOS gates exceed
  3.3 V (`FAIL`).

**None of this is a pass.** Of the record's 375 scenario windows, 291 are
`INCOMPLETE` and 84 are `FAIL` (on 29 of the 75 points). The `FAIL`-free sets
above are `INCOMPLETE`: only gate-to-source has a published bound, it is stated
at 27 °C only (hot and cold results within it are `OFF_TEMPERATURE`), and every
other pair is `OPEN`.

## Candidates

| | doubler | isolated-NMOS doubler | stacked doubler |
|---|---|---|---|
| no `FAIL` at all corners | clock ≤ 3.3 V | clock ≤ 3.3 V | at no clock limit |
| lowest corner mean of `out` at 10 mA, clock 3.0 V | 5.515 V | 5.474 V | 5.454 V |
| NMOS gate-body / drain-source peak, clock 3.0 V (`OPEN`) | 6.48 / 3.96 V | 2.82 / 2.82 V | 6.63 / 3.65 V |
| NMOS / PMOS body-diode forward peak (`OPEN`) | 0.39 / 0.55 V | 1.07 / 0.97 V | 0.12 / 1.27 V |

- **Stacked doubler** fails at startup: its cascode NMOS gate bias is up before
  the flying nodes are, reaching 4.1 to 4.8 V gate-to-source. It also fails at
  shutdown on `ff` corners at 3.63 V. Only this one ideal bias scheme was
  tried, so this does not rule out stacking.
- **Isolated NMOS** lowers the NMOS gate-body and drain-source peaks, at the
  price of more forward bias on the body diodes during startup.

## Margin and open questions

- At a 3.3 V clock rail the worst NMOS gate peak is 3.282 V (`ff`, 125 °C),
  18 mV under a bound stated at 27 °C. One rerun of that point with a 5x smaller
  maximum timestep gave 3.281 V (a local probe, not in the record). At 3.0 V the
  peak is 3.006 V. The PDK model's own warning threshold is 3.0 V and is
  unexplained (DR-0002).
- Every candidate forward-biases a body diode above the 0.3 V that the sibling
  pumps screen at. No such limit is in force here.
- The `cap_cmim` plates see up to about 4.4 V in the doubler; its operating
  limit is `OPEN`.
- The PMOS n-well sits at `out`, up to 6.7 V above the substrate (`OPEN`).

## What the model leaves out

- Clocks, clock rail, cascode bias, load and discharge switch are ideal. A real
  driver and level shifter will lower the output and add their own stress.
- Startup and shutdown depend on this sequence: `VIN` ramp 0.2 us, clock
  soft start 1 us, soft stop 0.5 us, `out` discharged to `VIN` by an ideal
  switch before `VIN` falls. Fault sequences are covered separately, under
  "Shutdown, isolation and restart".
- Flying-capacitor plate parasitic: an extracted estimate for 50 x 50 um units,
  not an upper bound. Each capacitor is 100 such units; no other size is used.
- Switch sizes, capacitor size and the 50 MHz clock are not optimised. No
  ripple, efficiency or shutdown-current number is claimed.
- The isolation well outline (100 x 100 um) is assumed; `isolbox` uses the
  `dio_tt` section at every corner.
- Peaks are over solver samples (maximum step 0.25 ns).

## Carry forward

The cross-coupled doubler with a clock rail limited to about 3.0 V. Consider
isolated NMOS if a limit on gate-body or drain-source stress is ratified, after
the startup forward bias is dealt with.

## Shutdown, isolation and restart

The #5 control assumes a live clock, a sink at `VIN` and enough time for its
discharge switch to act. Record
[`20261230-033117-c828d44-sequencing`](../sim/topology/records/20261230-033117-c828d44-sequencing.md)
removes those assumptions: five corners, clock limit 3.0 V, all 45 units
scored, each on a verified ngspice 47 (floor: 46), and the control matching
the #5 record. Every fault after startup
begins at **no load**.

| Case | Over the published 3.3 V \|VGS\| bound (FAIL) | Forward junction over the 0.3 V screen, after the event |
|---|---|---|
| `VIN` driven to 0, `out` charged | `xmn1`, `xmn2`, `xmp1`: 5.25–5.90 V, at least 1.59 us (still over at the end) | none |
| no discharge switch | `xmn1`, `xmn2`, `xmp1`, `xmp2`: 4.05–4.70 V, at least 0.30–0.35 us (still over at the end; the `xmp` pair hit depends on the corner) | none |
| 40 ns outage, restart into charged `out` | `xmn1`, `xmn2`, `xmp1`: 5.25–5.93 V, 0.18–0.20 us in total | `xmp1` body-drain: 0.61–0.70 V, 8–17 ns |
| `VIN` disconnected | none | none (see below) |
| `clk` or `clkb` stopped high | none | none |
| 2 ns `VIN` rise | none (peak 3.006 V) | none added by the edge; the hits are the control's |
| control | none | `xmp1`, `xmp2` body-drain at the `VIN` fall, 4 of 5 corners: up to 0.42 V, 0.16 us |

The startup junction hits of the control (body-drain of the PMOS pair up to
0.55 V, body-source of the NMOS pair up to 0.39 V) recur in every case.

"none" is not a pass. The checker verdict stays `INCOMPLETE`: no other pair
has a published bound, and some reach 5.9 V when `VIN` is grounded or
restarted. The 0.3 V screen is DR-0002's proposal, which is not in force.
The disconnected case says little about a real supply. The ideal clocks draw
no current from `VIN`, and the rail falls only 17–42 mV between disconnection
and the end of the run at 4.6 µs. The finer-timestep repeat of the fast ramp
moved the worst peaks by 0.3 mV and the time above the screen
by 0.1 ns; the other cases were not repeated. Latch-up and parasitic bipolar
conduction are not shown by these runs.

### What the shutdown and isolation circuit must do

- Keep every gate within 3.3 V of its source when `VIN` goes away with `out`
  charged. Waiting is not enough: the 10 Mohm leak leaves `out` charged. Either
  discharge `out` and the flying nodes into a known sink, or isolate them and
  hold the gate voltages within rating.
- Do the same when the normal discharge path does not act, including a loss of
  `VIN` too fast or too early for a timed discharge. The path must not depend
  on a live clock or on `VIN` still being up.
- Qualify restart against the charge left on `out` and the flying nodes. The
  40 ns outage exceeds the gate bound and forward-biases `xmp1` when the clocks
  restart. Keep the clocks off until the pump is in a known state for the
  actual `VIN` and `out`.
- Check body-diode and well paths when choosing the isolation, and check the
  added devices against their own ratings.
- A stopped clock and a fast `VIN` rise showed nothing over the bound at no
  load with ideal drivers. They remain to be checked with the real drivers
  (#6), under load, and, for disconnection, with a supply node that the
  circuit can actually discharge.

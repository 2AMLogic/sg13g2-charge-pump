# Closed-loop SG13G2 doubler

The selected circuit skips oscillator pulses and parks one loaded phase high
between bursts. At 3.3 V, 27 °C, its settled output averaged **5.002 V at no
load, 4.974 V at 10 mA and 5.002 V after release**. The highest clock-rail
sample across the two points and their half-step repeats was 2.6225 V.
Both complete transients scored `INCOMPLETE` with zero `FAIL` checks. The
4.80–5.20 V band is exploratory. [Integrated netlist](regulated/doubler.spice)
and [proposed output target, row 2](https://github.com/2AMLogic/sg13g2-charge-pump/pull/13)

![Nominal transient showing output rise, clock rail, load steps, regulated output ripple and enable falling with VIN present.](../sim/regulated/records/20261231/nominal.png)

The shaded region in the top panel is the exploratory output band.

## Circuit and assumptions

- The pump uses two 1,000 µm NMOS and two 2,500 µm PMOS switches, with 100
  parallel 50 × 50 µm MiM units per flying bank (about 376 pF typical).
  This is the 100-unit finalist from the [sizing study](doubler-sizing.md).
- The rail comes from `VIN` through an 18,000 µm HV NMOS source follower.
  EN switches a PMOS header in the follower's gate-bias divider. The two 30 kΩ
  resistors limit the header's gate swing. The 1 kΩ / 80 kΩ network biases the
  follower gate. A 133-unit MiM bank decouples its source. The available rail
  depends on device threshold, body effect and driver current.
- Three series `rhigh` resistors (each 15 × 1 µm), an EN-gated HV NMOS and a
  fourth `rhigh` (12 × 1 µm) divide VOUT. Opening the switch leaves the sense
  gate connected to the bottom resistor. A differential NMOS pair compares the
  tap with REF. Its PMOS mirror and decision buffers run from the clock rail.
  Two inverters drive the ring enable. Stopping the five-stage ring holds the
  final phase until VOUT falls far enough to request another burst.
- The reference model delivers 1.050 V at EN high, tracks EN during transitions
  and draws its pin current plus an assumed 20 µA quiescent current from VIN.
  At EN low the model drives 0 V with zero modeled quiescent current. The
  assumed trimmed accuracy of ±0.5% (±5.25 mV) contributes about ±25 mV at VOUT
  through the nominal divider gain of 4.75. The runs use the center value.
  The model has zero output impedance and omits noise, settling and mismatch.
  The candidate external reference quotes a ±16% untrimmed target.
  [Reference candidate](https://github.com/2AMLogic/sg13g2-bandgap)
- VIN, the 0/2.5 V EN source, load sink, 10 nF output capacitor and 0.05 Ω
  series ESR are ideal bench elements. The rail-bias resistors, 4 kΩ tail
  resistor and 3 MΩ decision-node bleed are ideal. All use their stated
  values with zero modeled tolerance. Current probes are 0 V sources.
  The feedback resistors use `res_typ` at the run temperature.
- Every efficiency result includes the extracted flying-plate estimate, with
  3.1274% of the typical unit capacitance on the clock side and 0.5883% on the
  pump side, both to AC ground. Those parasitics stay fixed when MiM changes to
  `cap_bcs`. The delay and rail capacitors have grounded bottom plates and use
  the schematic MiM model. Interconnect parasitics and output ESL are omitted.
  [Parasitic model and extraction assumptions](../layout/mim_parasitics/plate_parasitics.spice)

## Load sequence and stress

VIN ramps from 0 to its final value in 0.25 µs and stays there through 84 µs.
VOUT starts at 0 V. EN rises from 0.30 to 0.35 µs. The load steps from 0 to
10 mA at 32 µs and back to 0 mA at 44 µs, each over 20 ns. EN falls from
76 to 76.05 µs. The nominal point uses `mos_tt`, 27 °C, 3.30 V, `cap_typ`.
The hot point uses `mos_ss`, 125 °C, 3.63 V, `cap_bcs`.

The bench searches 7–32, 36–44 and 51–76 µs for complete bursts. Each begins
at the ring-enable rising crossing of 50% of the instantaneous clock rail.
Means are time-weighted with interpolated window endpoints.

| Point | Load | Measured window (µs) | Bursts | Mean VOUT (V) | Min–max VOUT (V) |
|---|---|---:|---:|---:|---:|
| Nominal | 0 mA | 12.183–28.965 | 3 | 5.0024 | 4.9849–5.0172 |
| Nominal | 10 mA | 36.253–43.794 | 22 | 4.9743 | 4.9537–4.9874 |
| Nominal | Released | 51.619–73.993 | 4 | 5.0024 | 4.9849–5.0172 |
| Hot | 0 mA | 9.953–27.661 | 2 | 5.0273 | 4.9947–5.0576 |
| Hot | 10 mA | 36.156–43.961 | 42 | 4.9950 | 4.9540–5.0305 |
| Hot | Released | 51.250–68.958 | 2 | 5.0273 | 4.9947–5.0576 |

The SOA inventory covers 79 PDK instances in the selected circuit. Each peak
below uses all solver samples from power-up through disable. The two pump NMOS
gate-to-source voltages have opposite signs and equal magnitudes.

| Point and maximum step | Peak clock rail (V @ µs) | Peak pump NMOS abs(VGS), XMN1 and XMN2 (V @ µs) | FAIL | OPEN | OFF_TEMPERATURE | PASS | Overall |
|---|---:|---:|---:|---:|---:|---:|---|
| Nominal, 0.5 ns | 2.3176 @ 4.7541 | 2.2757 @ 2.0471 | 0 | 551 | 0 | 67 | INCOMPLETE |
| Hot, 0.5 ns | 2.6218 @ 62.4080 | 2.6523 @ 32.0858 | 0 | 551 | 67 | 0 | INCOMPLETE |
| Nominal, 0.25 ns | 2.3176 @ 4.7207 | 2.2757 @ 2.1085 | 0 | 551 | 0 | 67 | INCOMPLETE |
| Hot, 0.25 ns | 2.6225 @ 5.2014 | 2.6526 @ 32.3618 | 0 | 551 | 67 | 0 | INCOMPLETE |

Halving the maximum step moved each settled mean by less than 0.031 mV.
The hot output peak increased by 25.2 mV and occurred during startup in the
repeat. The snapshots below retain both observations.
[Nominal repeat](../sim/regulated/records/20261231/half-step-nominal.json) and
[hot repeat](../sim/regulated/records/20261231/half-step-hot.json)

The historical 3.3 V screen is clear at the targeted hot corner, including
startup and both no-load periods. The governing pump NMOS sample there occurs
during the response to load application. The largest gate-source magnitude of
any device in the 0.5 ns hot run was 2.6804 V on the phase driver `xb1.xn` at 27.679 µs. The HV
gate bound is published at 27 °C. The other temperature and terminal ratings
remain unresolved. The complete PVT grid belongs to #37.
[Per-device checks](../sim/regulated/records/20261231/soa.tsv) and
[stress-limit decision record](../spec/decision-records/DR-0002-stress-limits.md)

## Regulation and phase choice

Three nominal runs use the same 1 mA and 10 mA loads, VIN, capacitor bank and
output network. The light load ramps on from 4 to 4.02 µs and steps to 10 mA
from 16 to 16.02 µs. The search windows are 7–16 and 20–28 µs. For continuous
operation the bench integrates complete loaded-clock periods. Input power is
the mean instantaneous power delivered by **VIN and EN**, including the pump,
rail, drivers, control and reference. Output power is the mean of VOUT times
external load current. Divider current is an internal loss.

| Method and phases | 1 mA VOUT (V) | Input (mW) | Efficiency | 10 mA VOUT (V) | Input (mW) | Efficiency |
|---|---:|---:|---:|---:|---:|---:|
| Pulse skipping, complementary | 4.995 | 10.312 | 48.45% | 4.974 | 91.806 | 54.18% |
| Continuous amplitude, complementary | 4.949 | 22.738 | 21.76% | 4.840 | 88.789 | 54.51% |
| Pulse skipping, interlocked | 4.993 | 29.738 | 16.79% | 4.829 | 149.946 | 32.21% |

The amplitude control powers the error mirror from VIN and drives the follower
gate directly. Its ring runs continuously. Pulse skipping more than doubles
light-load efficiency while giving similar 10 mA efficiency and a mean closer
to 5 V. The interlocked control keeps the ring enabled throughout its 10 mA
window. At full clock rate its output ranges from 4.797 to 4.837 V.

The timing decision uses **CLK and CLKB at the loaded driver outputs**.
A phase is high above `max(0.1 V, 0.10 × instantaneous rail)`. The signed gap
is incoming rise time minus outgoing fall time for a complete handover,
minimized over both directions. Overlap integrates all intervals where both
are high, including the initial rail ramp before the first complete handover.

| Run | Startup min gap / overlap, 0–4 µs (ns) | Settled 10 mA window (µs) | Settled min gap / overlap (ns) |
|---|---:|---:|---:|
| Pulse skipping, complementary, nominal sequence | −18.795 / 144.068 | 36.253–43.794 | −0.344 / 123.037 |
| Pulse skipping, complementary, comparison | −18.795 / 144.068 | 20.183–27.789 | −0.344 / 124.157 |
| Continuous amplitude, complementary | −155.792 / 311.410 | 20.018–27.965 | −0.367 / 134.255 |
| Pulse skipping, interlocked | +1.974 / 82.189 | 20.009–27.974 | +1.978 / 0.000 |

For this exploratory design we accept the measured overlap. Complementary
drive supplied 10 mA at 54.18% efficiency. Enforcing a positive settled gap
cost about 22 percentage points and still left startup overlap. The contribution of individual loss mechanisms remains unresolved.
[Earlier open-loop timing study](clock-generator.md)

## Divider exposure at peak output

The highest selected-circuit VOUT across both step sizes was **5.08280 V** at
the hot corner. The amplitude-control comparison reached **5.11801 V**. These
are simultaneous signed differences at each output peak. XDIV is the switch
between the third upper resistor and the tap. XFB senses the tap at its gate.

| Peak sample | VOUT (V) | Time (µs) | XRT1 (V) | XRT2 (V) | XRT3 (V) | XRB (V) |
|---|---:|---:|---:|---:|---:|---:|
| Selected, hot | 5.05761 | 60.23948 | 1.32595 | 1.32595 | 1.32594 | 1.06265 |
| Selected, hot half-step | 5.08280 | 2.51788 | 1.33249 | 1.33249 | 1.33248 | 1.06789 |
| Amplitude control, nominal | 5.11801 | 3.42438 | 1.34408 | 1.34407 | 1.34409 | 1.07658 |

| Same peak sample | XFB VGS (V) | VGD (V) | VGB (V) | XDIV VGS (V) | VGD (V) | VGB (V) |
|---|---:|---:|---:|---:|---:|---:|
| Selected, hot | 0.83461 | 0.54612 | 1.06265 | 1.43735 | 1.42023 | 2.50000 |
| Selected, hot half-step | 0.83968 | 0.62729 | 1.06789 | 1.43211 | 1.41467 | 2.50000 |
| Amplitude control, nominal | 0.84006 | −1.80789 | 1.07658 | 1.42342 | 1.41422 | 2.50000 |

SG13G2 specifies the HV NMOS gate-source bound for L ≥ 0.6 µm and the PMOS
bound for L ≥ 0.5 µm. Both sense and switch meet the NMOS length condition.
At 125 °C the gate-source result is `OFF_TEMPERATURE`. The Rhigh entry gives
a current-density rating of 0.6 mA/µm for 11 years at 105 °C. Operating
bounds for all four resistor drops, MOS VGD and VGB are `OPEN`.
After disable the switch drain rises toward the held output. XDIV reaches
|VGD| = 5.0064 V at nominal and 5.0078 V hot in the 0.5 ns runs.
[Process specification, §§2.4, 2.5, 2.9](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/v0.3.0/ihp-sg13g2/libs.doc/doc/SG13G2_os_process_spec.pdf)
and [checker bounds](../sim/harness/soa_limits.json)

## Bias shutdown

The enabled column covers the nominal 10 mA window above. From 82–84 µs,
VIN is 3.30 V and EN is 0 V. Positive current enters the named branch.
Some probes share a current path. The VIN row gives the supply total.

| Branch | Enabled mean (µA) | EN-low mean (nA) | EN-low peak magnitude (nA) |
|---|---:|---:|---:|
| Mirror reference arm, Vleft | 26.512 | 0.2502 | 0.2884 |
| Mirror feedback arm, Vright | 26.463 | 0.2611 | 0.3009 |
| Shared tail, Vtail | 52.578 | 0.00273 | 0.00284 |
| Decision-node bleed, Vbleed | 0.392 | 0.000109 | 0.000127 |
| Output divider, Vdiv | 58.491 | 0.00198 | 0.00198 |
| Header bias divider, Vbias | 54.828 | 0.000177 | 0.000177 |
| Follower gate feed, Vgate | 40.443 | 0.000809 | 0.000809 |
| Follower gate bleed, Vdrivebleed | 40.448 | −0.0000022 | 0.0000036 |
| Rail pass drain, Vpass (includes dynamic load) | 17,675.729 | 0.0448 | 0.0448 |
| Reference VIN port, Vrefsup | 19.999 | −0.0449 | 0.0512 |
| Reference quiescent branch alone | 20.000 | 0 | 0 |
| REF pin into sense gate, Vrefport | −0.00123 | −0.0449 | 0.0512 |
| EN pin into circuit | −0.00121 | −0.00491 | 0.00511 |
| Total at VIN | 27,810.099 | −0.0796 | 0.0860 |

The residual criterion here is a peak magnitude below 1 nA on each bias or
interface branch. Each intentional DC bias path must also fall below 1% of
its enabled mean. The largest measured off-branch magnitude was 0.301 nA on
the feedback mirror arm. All branches meet the applicable checks. The decision buffers, ring
and drivers use the pass rail and have no separate DC bias supply. The model
explicitly turns off reference quiescent current. VOUT still holds 5.0063 V
and the clock rail 2.2913 V in this window. Isolation, discharge and the
complete disabled-state current study belong to #36.

The figures on this page describe the circuit before #36 added
[input isolation and output discharge](isolation.md). `regulated/doubler.spice`
now includes it, so a rerun of the bench simulates the protected circuit.

## Reproduce

From the repository root, point `SG13G2_PDK_PATH` at an IHP-Open-PDK v0.3.0
variant with the compiled OSDI models. The commands use a fresh output
directory. The simulator writes one standalone circuit, log and raw solver-step
waveform per case. The Python bench scores those samples before writing the
summary and full per-device table.

```sh
sim/tools/build-osdi.sh --check
python3 sim/regulated/bench.py sim/build/regulation-35
```

The recorded runs used ngspice 47, one thread, Gear order at most two and
0.5 ns maximum step for the five primary cases. Repeat a full load sequence
with `--case nominal --maxstep-ns 0.25` or `--case hot --maxstep-ns 0.25`
and a new output directory. The record gives the library sections, OSDI hashes,
actual deck and wave hashes, and exact cycle windows. To render the figure
with matplotlib and NumPy, run
`python3 sim/regulated/plot.py sim/build/regulation-35/nominal/wave.dat nominal.png`.
[Measurements](../sim/regulated/records/20261231/measurements.json) and
[bench](../sim/regulated/bench.py)

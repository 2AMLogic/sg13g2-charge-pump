# Input isolation and output discharge

The [regulated doubler](regulation.md) now disconnects its pump switches from
`VIN` and discharges `VOUT` when `EN` falls or the supply is lost. The circuit
is [`regulated/protection.spice`](regulated/protection.spice); the pump with
its isolated input is [`regulated/pump.spice`](regulated/pump.spice). Issue #36.

**Status: incomplete. #36 is not met.** One required run fails and several do
not converge (see [Results and open items](#results-and-open-items)).

## Why the input needs a series switch

With the supply driven to 0 V, the cross-coupled NMOS pair conducts a charged
flying node into the grounded input. The other flying node stays at the output
voltage, which puts about 4.9 V across HV gates. No output discharge is fast
enough to prevent this: the supply falls in 10 ns and the output holds 10 nF.

## Circuit

| Part | Devices | Job |
|---|---|---|
| Series isolator | `XMiso`, HV PMOS, 10,000 µm | Feeds only the pump switches. Source and body are on the pump side (`vpump`), so the body diode cannot conduct back into `VIN`. |
| Isolator drive | `XNonEn`, `XNonVin`, `Rgs` 500 kΩ, `Rgon` 100 kΩ | Pulls the gate to 1/6 of `vpump` only while `EN` is high and `VIN`/2 turns on an NMOS. |
| Held rail | `XDhold` (diode-connected HV PMOS), `XChold` (60 MiM units, about 225 pF) | Keeps a copy of `VIN` (less one forward drop) after the supply goes. |
| Fast turn-off | `XMoff`, HV PMOS, 2,000 µm | Source on the held rail, gate on `VIN`. A falling supply turns it on and it lifts the isolator gate. No clock, timer or sustained `VIN` is involved. |
| Output discharge | `XMdis`, HV NMOS, 50 µm; `Rdg` 1 MΩ, `Rdg2` 6 MΩ; `XNdisEn`, `XNdisVin` | The gate sits at 6/7 of the held rail unless `EN` and `VIN` are both present. |

The clock rail, drivers and control stay on `VIN` ahead of the isolator.

### Body diodes and wells

- `XMiso`: n-well on `vpump`. `VIN` can forward-bias the drain junction and
  charge `vpump` to about one diode drop below `VIN`. With the pump NMOS gates
  low this does not reach the output. In the other direction the junction is
  reverse-biased.
- `XDhold` and `XMoff`: n-wells on the held rail. `XDhold`'s source junction
  is the charging path and is forward-biased by design during charging.
- `XMdis` and the four gate NMOS: bodies on the substrate.
- The pump's PMOS body diodes still tie each flying node to at most one diode
  drop above `VOUT`, so the flying nodes follow the output down.

## Results and open items

Record [`20261231-093544-b4cf87e`](../sim/isolation/records/20261231-093544-b4cf87e.md)
is the current circuit. 103 runs were submitted and 90 completed. The only
`FAIL` results are the two below.

| Item | State |
|---|---|
| `vin_disc_noload_ffm40` | **FAIL.** `xmn1`, `xmn2`, `xmp2` reach 3.338 V `VGS` at 40 us, still rising. With no load `VIN` sags slowly (1.53 V at 40 us). The isolator is still on (`gi` 1.03 V, `vpump` 1.54 V), so node `a` follows `VIN` while `b` stays at 4.88 V. |
| `held_out_cold_noload_tt27` | `FAIL`, expected. Not a required case (see below). |
| 12 of 18 disabled-current runs | ngspice "timestep too small" during startup with the 2 ns maximum step. |
| `clk_high_load_ffm40`, `clkb_high_load_ffm40` | "Timestep too small" at 9.68 us, even at 0.2 ns. A local run of the `clk_high` deck converged at 0.2 ns with `itl4=100`, which the batch deck does not set. |
| Six `long_off` and two regulation runs | Not submitted: the shared fleet's vCPU budget left too little time. |

The disconnect failure needs an undervoltage threshold that opens the isolator
and starts discharge well before `VOUT - VIN` reaches 3.3 V. The present
"`VIN` is up" sense is one NMOS threshold on `VIN`/2, which is too low.

Record [`20261231-074520-2e7084c`](../sim/isolation/records/20261231-074520-2e7084c.md)
is **superseded**. Its discharge gate was tied to the held rail and exceeded
3.3 V at 3.63 V `VIN` (up to 3.51 V on `XMdis`). It is kept because it has the
`long_off` and regulation runs: regulated means of 5.002 / 4.975 / 5.002 V
(no load / 10 mA / released) with the isolator in the path, and a disabled
current table over all 18 points (1.78 to 2.22 uA, 25-30 us window, still
drifting by about 2 %). Most of that current is the 2 Mohm `VIN` sense divider.

The record with the old circuit also shows that the #35 bench's screen for a
1 nA bias residual now reports `vdrivebleed` (123 nA) and `vpass` (21 nA) at
82-84 us. Discharging `VOUT` drains the clock rail through the parked driver,
and the follower gate is still recovering in that window.

No numerical limits are proposed yet: the current table is incomplete for the
current circuit.

## What the block does not cover

- **A voltage forced onto `VOUT` of a block that was never powered.** The held
  rail is empty, so the discharge device is off and the pump latches with more
  than 3.3 V across three gates (`held_out_cold` in the record: 5.2 V, `FAIL`).
  The same must be expected once the held rail has leaked away while an
  external source still drives `VOUT`. The longest span simulated is 92 µs
  after supply loss, in the superseded record. `VOUT` must not be driven while the block is unpowered.
- **An external source holding `VOUT` up.** While the held rail lasts, the
  discharge device sinks current from that source (see the record's `out->in`
  rows). There is no current limit other than the device.
- `XMdis` sees the full output across drain and gate while the pump runs. No
  `VGD` or `VDS` bound is published, so this stays `OPEN`.

## Remaining ideal elements and gaps

- All resistors are ideal, with zero tolerance: `Rgs`, `Rgon`, `Rsense1/2`,
  `Rdg`, `Rdg2`. So are the resistors and the reference model listed in
  [regulation.md](regulation.md#circuit-and-assumptions).
- `VIN`, `EN`, the load sink, the 10 nF capacitor with 0.05 Ω ESR, the feed
  switch, its 1 nF node capacitance and the stopped-phase override are bench
  elements.
- No layout, interconnect parasitics, latch-up or parasitic bipolar model.
  Device mismatch is not simulated.
- Stress verdicts stay `INCOMPLETE`: see
  [DR-0002](../spec/decision-records/DR-0002-stress-limits.md). The HV gate
  bound is published at 27 °C only.

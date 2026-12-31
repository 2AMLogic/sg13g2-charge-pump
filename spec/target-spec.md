# Target specification: sg13g2-charge-pump

**Status: proposed**

On merge, this PR ratifies the gate-stress rule in row 8 with the operator's
sign-off, following distinct EE and market reviews and a green
`2am/ratification` check. The other rows are proposed design targets and test
conditions. [Ratification procedure](../CLAUDE.md)

The decision record explains the targets and the scope of the existing
simulations. The stress-limits record gives the sources for each bound.
[DR-0001](decision-records/DR-0001-output-voltage.md) and
[DR-0002](decision-records/DR-0002-stress-limits.md) (`Status: proposed`)

## Common test conditions

Unless a row says otherwise:

- **Grid:** MOS `tt`, `ff`, `ss`, `fs`, `sf` × die temperature −40, 27, 125 °C
  × `VIN` 2.97, 3.3, 3.63 V (45 points). Simulation temperature represents die
  temperature.
- **Capacitors:** MIM minimum, typical, maximum (1.35, 1.5, 1.65 fF/µm²; process
  specification §2.12, p. 13), with an explicit flying-capacitor plate
  parasitic. A schematic deck includes
  [`plate_parasitics.spice`](../layout/mim_parasitics/plate_parasitics.spice),
  as its header directs; its values are an extracted estimate for a 50 × 50 µm
  unit, not an upper bound. An extracted netlist already contains the parasitic,
  so the file is not added to it.
- **Clocks and control:** the bench drives the external `EN` input. The pump
  supplies its own clock rail from `VIN` and generates its clock phases and
  control signals.
- **Stress** is checked over the whole transient: start from a discharged
  output, no load, load step, load release, shutdown, loss of supply with the
  output charged, and restart. Supply loss is run two ways, `VIN` driven to
  0 V and `VIN` physically disconnected. Restart begins with charge still on
  the output and flying nodes, including after a 40 ns outage.

"PS" below is the
[SG13G2 process specification](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/v0.3.0/ihp-sg13g2/libs.doc/doc/SG13G2_os_process_spec.pdf)
rev. 1.2 (IHP-Open-PDK v0.3.0). Page numbers are its printed "Page N of 26".

## Rows

"Status" is **RATIFIED** for a ratified row and `proposed` for a row that needs
a further record. It covers the Target entry, not the Stretch entry. The
Stretch entries are dispositioned by
[DR-0003](decision-records/DR-0003-area-and-stretch-targets.md)
(`Status: proposed`); "Dropped" means no stretch target is carried, and
`OPEN` means none is set until the named evidence exists.

| # | Parameter | Target | Stretch | Test condition and corners | Source | Settled by | Status |
|---|---|---|---|---|---|---|---|
| 1 | Input supply (`VIN`) | 3.3 V ± 10 % (2.97–3.63 V), −40 to 125 °C die temperature | — | Fixed 3.3 V rail. Qualify pump operation over all 45 points with the pump's own clock rail and gate drive, including 3.63 V startup and shutdown | [`sky130-charge-pump` draft](https://github.com/2AMLogic/sky130-charge-pump/blob/c6c41a62b28855fd83b8c90a5aef1c926a12ba74/README.md); evidence in DR-0001 | #34 | `proposed` |
| 2 | Regulated output (`VOUT`) | 5.00 V ± 4 % (4.80–5.20 V), **conditional** on closed-loop verification and disposition of unresolved stress limits | Dropped (DR-0003) | DC average at 0 and 10 mA across the full grid and capacitor corners, including reference, divider and comparator error. Check stress over the full transient | DR-0001; ideal-clock study (#5) | #34, [#40](https://github.com/2AMLogic/sg13g2-charge-pump/issues/40) and DR-0002 | `proposed` |
| 3 | Load current | ≥ 10 mA continuous while enabled | Dropped (DR-0003) | `VOUT` inside row 2 at steady 10 mA, full grid and capacitor corners | Sibling drafts and the example external bridge load in DR-0001 | #34 (use case and continuous-load evidence) | `proposed` |
| 4 | Output ripple at 10 mA | ≤ 60 mVpp design target, conditional on closed-loop verification | Dropped (DR-0003) | Peak to peak over complete steady-state regulation cycles, full grid and capacitor corners. External `COUT` = 100 nF effective at operating bias and temperature, ESR 0–0.10 Ω | Sibling draft and droop budget in DR-0001 | #34 | `proposed` |
| 5 | Power efficiency | ≥ 60 % at both 5 and 10 mA, conditional on closed-loop verification | Dropped (DR-0003) | Regulated output at `tt`, 27 °C, 3.3 V. Divide average load power by average input power from `VIN`, including the clock rail, drivers, control and flying-capacitor plate parasitic | Sibling target and input-current budget in DR-0001 | #34 | `proposed` |
| 6 | Startup from `EN` | ≤ 50 µs to 4.80 V into 1 nF, no load. Time into the row 4 capacitor is `OPEN` | `OPEN`: 10 µs is an unverified candidate, pending a run with the isolator, #37 (DR-0003) | `EN` rise from a discharged output, full grid. Repeat at no load with row 4 capacitance and ESR. Check stress throughout | Sibling draft and charge budget in DR-0001 | #34 | `proposed` |
| 7a | Shutdown current | ≤ 1 µA from `VIN` at 27 °C | Dropped (DR-0003) | `EN` = 0, all five MOS corners, 3.63 V, output discharged, whole block in the deck. Report 125 °C current alongside the 27 °C result at the same bias and corners | Sibling draft and leakage budget in DR-0001 | #34 | `proposed` |
| 7b | Output state in shutdown | Isolate `VIN` and `VOUT` in both directions, including body-diode paths, and discharge `VOUT` to ground inside the block. Maximum discharge time, residual voltage and isolation leakage are `OPEN` | — | Disable from 5.20 V at no load with the row 4 capacitor and ESR. Measure time and residual voltage, and check leakage in both directions separately from pulldown current. Check stress across the full grid | DR-0001; fault-sequencing study (#19) | #34 | `proposed` |
| 8 | Gate stress, high-voltage devices | Foundry maximum `VGS` ≤ 3.3 V at 27 °C for L ≥ 0.6 µm (NMOS, iNMOS) or ≥ 0.5 µm (PMOS). The project applies it to \|`VGS`\|, in both directions; that is its own reading. Shorter gates have no sourced bound and fail the project check | — | Check every device throughout the transient, including the supply-loss and restart cases of the common test conditions. Reject \|`VGS`\| > 3.3 V anywhere in the full grid. At −40 or 125 °C, an in-range peak is `OFF_TEMPERATURE` and remains unresolved | PS §2.4–§2.6, pp. 9–10; DR-0002 | Other temperatures: `OPEN`, [#40](https://github.com/2AMLogic/sg13g2-charge-pump/issues/40) | **RATIFIED** |
| 9a | Gate-drain, gate-body, drain-source and well stress | `OPEN` | — | Every peak reported by device and pair; never counted as passed | The process specification states no operating limit; model-file figures are not adopted (table below; DR-0002) | [#40](https://github.com/2AMLogic/sg13g2-charge-pump/issues/40) | `proposed` |
| 9b | Forward bias of any body or well junction | `OPEN` (siblings check ≤ 0.3 V; not adopted) | — | As 9a | No operating limit is published (DR-0002) | [#40](https://github.com/2AMLogic/sg13g2-charge-pump/issues/40) | `proposed` |
| 10 | Area | `OPEN` as a limit; schematic planning estimate 2.0 mm², not pass/fail (siblings: ≤ 0.65 mm² draft, 0.58 mm² drawn). The estimate's MiM area exceeds the PDK's recommended 174,800 µm² per chip | Dropped (DR-0003) | Bounding box of the DRC-clean, LVS-matched macro, including on-block capacitors, switches and isolation, clock and regulation circuitry, routing, wells and guard rings. Exclude the top-level pad ring and external capacitor. Measured as width × height of that box, all layers, once a layout exists | [DR-0003](decision-records/DR-0003-area-and-stretch-targets.md) | A later record, from the macro layout; re-estimate triggers in DR-0003 | `proposed` |

The README draft has 11 rows. Here its "shutdown current and output state" row
is split into 7a and 7b, and its two stress rows that are not high-voltage gate
stress are 9a and 9b.

## Stress limits per device and terminal pair

This table summarises
[DR-0002](decision-records/DR-0002-stress-limits.md), which is its source; a
change starts there. An entry is a sourced `VGS` number, with its page, or
`OPEN`. The process specification writes `VGS ≤ …` with no absolute value, for
PMOS too; applying each number to the magnitude, in both directions, is this
project's reading (DR-0002). The `VGS` numbers hold only at the temperature
shown.

DR-0002 found no limit for the `OPEN` entries; [#40](https://github.com/2AMLogic/sg13g2-charge-pump/issues/40) tracks their disposition,
and that of other temperatures. What remains is an operator
decision: ask IHP, and until then say whether design work may use DR-0002's
proposed screens (not in force, and never a pass). Before tape-out, each entry
still `OPEN` needs a sourced limit or a reviewed risk acceptance naming the
node, peak and duration. DR-0002 also gives the checker's `OFF_TEMPERATURE` and
`INCOMPLETE` verdicts and the proposed flag for peaks over the model-card
warning thresholds. The checker is
[`soa.py`](../sim/harness/soa.py); running it on live waveforms is issue #8.

| Device | `VGS` | `VGD` | `VGB` | `VDS` | S/D–body reverse | S/D–body forward |
|---|---|---|---|---|---|---|
| HV NMOS (`sg13_hv_nmos`) | 3.3 V, 27 °C, L ≥ 0.6 µm (PS §2.4, p. 9) | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |
| HV isolated NMOS (`sg13_hv_nmos` in an isolation box) | 3.3 V, 27 °C, L ≥ 0.6 µm (PS §2.6, p. 10) | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |
| HV PMOS (`sg13_hv_pmos`) | 3.3 V, 27 °C, L ≥ 0.5 µm (PS §2.5, p. 9) | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |
| LV NMOS (`sg13_lv_nmos`) | 1.65 V, 125 °C (PS §2.1, p. 7) | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |
| LV PMOS (`sg13_lv_pmos`) | 1.65 V, 125 °C (PS §2.2, p. 8) | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |
| LV isolated NMOS | 1.65 V, 125 °C (PS §2.3, p. 8) | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |

| Other structure | Voltage across | Reverse | Forward |
|---|---|---|---|
| n-well to substrate or p-well | junction | `OPEN` | `OPEN` |
| Isolated p-well to buried n-layer / n-well ring (`dpwdnw`) | junction | `OPEN` | `OPEN` |
| Buried n-layer to substrate (`ddnwpsub`) | junction | `OPEN` | `OPEN` |
| MIM capacitor (`cap_cmim`) | plate to plate | `OPEN` (either polarity) | — |
| Poly resistors (divider, discharge) | end to end and to substrate | `OPEN` | — |

The proposed design does not require any LV device. If one is used, its rows
apply, and it cannot sit across `VIN`.

### Published values that are not operating limits

These are listed so nobody mistakes them for limits. None is used to pass a
result.

| Value | Figure | Where |
|---|---|---|
| Drain-source breakdown minimum, HV NMOS / PMOS / iNMOS | 5.3 / 5.3 / 5.2 V | PS pp. 9–10, at `VGS` = `VBS` = 0, 100 pA/µm (p. 22) |
| Drain-source breakdown minimum, LV NMOS / PMOS / iNMOS | 2.0 / 2.2 / 2.0 V | PS pp. 8–9 |
| Junction breakdown, target only, no minimum | 12 V | PS pp. 8–10 |
| MIM breakdown minimum | 15 V | PS §2.12, p. 13 |
| "Maximum drain-source voltage" in the model-file headers, HV / LV | 3.3 / 1.5 V | `sg13g2_moshv_parm.lib` and `sg13g2_moslv_parm.lib`, line 52, v0.3.0; see DR-0001 |
| Simulator warning thresholds in the HV model cards | `VGS`, `VGD`, `VGB`, `VDS` 3.0 V; `VSB`, `VDB` 1.6 V | `sg13g2_moshv_parm.lib`, v0.3.0; see DR-0001 |

# DR-0003: Area budget and stretch targets

**Status: proposed**
**Date:** 2026-12-31
**Issue:** #12
**Changes:** row 10 Target text and the seven Stretch cells of
[`../target-spec.md`](../target-spec.md).
**Reviews needed:** EE and market (it changes spec rows).

## Decision

1. Carry **2.0 mm² as a planning estimate** of macro area (row 10). It is not a
   pass/fail limit, and the row 10 bound stays `OPEN` until a DRC-clean,
   LVS-matched macro has a measured bounding box. The estimate is schematic,
   with assumed footprint factors. No layout of the pump exists.
2. Set no stretch target for startup (row 6): it stays `OPEN`. 10 µs is a
   candidate to verify.
3. Drop the stretch entries of rows 2, 3, 4, 5, 7a and 10.

**Read before ratifying:** the estimate draws **1.172 mm² of MiM plate, 6.7
times the PDK's recommended maximum of 0.1748 mm² per chip** (rule `MIM.gR`,
[layout rules rev. 0.4](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/v0.3.0/ihp-sg13g2/libs.doc/doc/SG13G2_os_layout_rules.pdf),
section 6.11). The banks already on `main` draw 0.834 mm², 4.8 times it. It is
a recommendation, and the PDK deck checks it only when recommended rules are
switched on. The documentation read here does not give its reason. Merging this
record does not accept that excess: it needs its own disposition before
tape-out (a foundry answer, a reviewed risk acceptance, or a redesign with
less capacitance). Within the recommendation the whole chip would hold 69 units
of 50 × 50 µm, fewer than one flying bank.

## Pinned revisions

| What | Revision |
|---|---|
| Regulated pump netlist and measurements (#35), MiM geometry (#4) | `main` at [`208d167`](https://github.com/2AMLogic/sg13g2-charge-pump/tree/208d167528798309f3e66c1f4b636fa58f1b0386) |
| Isolation and discharge (#36), **unmerged**, in review as PR #43 | [`d896824`](https://github.com/2AMLogic/sg13g2-charge-pump/blob/d896824c7fa716d22f6588edc614f5e738a754db/design/isolation.md) |

## Area estimate

`python3 layout/area_budget/budget.py` reproduces the table.
[`budget.py`](../../layout/area_budget/budget.py) reads the #35 quantities from
the netlist and carries the #36 quantities as a transcribed list.

### Quantities and footprint assumptions

| Item | Quantity | Footprint assumption |
|---|---|---|
| Flying banks | 2 × 100 units of 50 × 50 µm | 54 µm pitch: 2,916 µm² per unit |
| Clock-rail decoupling | 133 units of 50 × 50 µm | same |
| Isolation/discharge capacitors (#36) | held rail 100, gate compensation 15 + 5 + 15 | same |
| Oscillator capacitors | 5 units of 20 × 20 µm | 24 µm pitch: 576 µm² per unit |
| Pump switches | NMOS 2 × 1,000 µm, L 0.6 µm; PMOS 2 × 2,500 µm, L 0.5 µm | MOS rule below |
| Clock-rail pass device | NMOS 18,000 µm, L 0.6 µm | MOS rule below |
| Clock drivers (two tapered chains) | NMOS 5,480 µm, PMOS 13,700 µm | MOS rule below |
| Oscillator, phase logic, comparator, enable and reference input | 276 µm of MOS | MOS rule below |
| Isolator and its drive (#36) | PMOS 10,000 µm and 6,500 µm, plus small devices; 386 µm of other MOS | MOS rule below |
| Discharge switch (#36) | NMOS 80 µm | MOS rule below |
| Divider resistors | 3 × 15 µm and 1 × 12 µm of `rhigh`, 1 µm wide | 2 µm line pitch |
| Ideal resistors in the netlists | 3.145 MΩ (#35), 36.2 MΩ (#36) | as `rhigh`: 1,360 Ω/sq, 1 µm wide, 2 µm pitch |
| EN and REF entry, protection, test access | not designed | 5,000 µm² allowance |

- **MiM pitch.** A unit is a 50 µm plate with 0.6 µm of Metal5 on each side
  (rule `MIM.c`). The remaining 2.8 µm of the pitch is assumed for plate
  spacing and feeds. The [extraction layout](../../layout/mim_parasitics/records/20261228-214500-4be62d2/findings.md)
  is one DRC-clean unit; it does not show an array. **No capacitor is credited
  as stacked over devices**: the plate-parasitic estimate assumes a particular
  route under the plate, and circuits there would change it.
- **MOS rule.** Active area is total width × (L + 0.38 µm), where 0.38 µm is a
  shared source/drain contact column (`Cnt.a` 0.16 µm and twice `Cnt.f`
  0.11 µm). It is multiplied by 3 for devices of 500 µm or more and by 8 for
  smaller ones, to cover gate contacts, metal straps, ties, wells and guard
  rings. The factors are assumptions; no transistor layout is checked in. The
  large-device straps also carry hundreds of mA peaks
  ([sizing study](../../design/doubler-sizing.md)) and are not yet sized.
- **Shared space.** 15 % of the component sum, for routing between blocks,
  supply straps and the outer guard ring.

### Arithmetic

| Component | mm² |
|---|---:|
| Flying banks: 200 × 2,916 µm² | 0.5832 |
| Clock-rail decoupling: 133 × 2,916 µm² | 0.3878 |
| Oscillator capacitors: 5 × 576 µm² | 0.0029 |
| Pump switches: (2,000 × 0.98 + 5,000 × 0.88) × 3 | 0.0191 |
| Pass device: 18,000 × 0.98 × 3 | 0.0529 |
| Clock drivers | 0.0599 |
| Oscillator, control, reference input | 0.0023 |
| Divider and bias resistors | 0.0047 |
| Isolation/discharge MiM: 135 × 2,916 µm² | 0.3937 |
| Isolation/discharge MOS | 0.0472 |
| Isolation/discharge resistors | 0.0533 |
| Interface allowance | 0.0050 |
| **Component sum** | **1.6120** |
| Shared space, 15 % | 0.2418 |
| **Estimate** | **1.8538** |
| Margin to the planning figure (7.9 % of the estimate) | 0.1462 |
| **Planning estimate, rounded up** | **2.0** |

MiM footprint is 1.368 mm², 85 % of the component sum, so the pitch and unit
count decide the result. Doubling every MOS footprint adds about 0.21 mm²
after shared space and exceeds 2.0 mm²; the margin covers roughly a 70 %
error in that column.

The sibling figures in row 10 (0.65 mm² draft, 0.58 mm² drawn) are for other
processes and circuits. This estimate is about three times them.

### Circuitry in flight and re-estimate triggers

#36 is included at `d896824`, at 0.49 mm² before shared space (0.3937 +
0.0472 + 0.0533). It is not merged and not fully verified: its replay
[record](https://github.com/2AMLogic/sg13g2-charge-pump/blob/d896824c7fa716d22f6588edc614f5e738a754db/sim/isolation/records/20261231-120145-0131073.md)
scored 53 of 123 planned traces. The 0.146 mm² margin is the only allowance for
later changes to it, about 40 MiM units after shared space.

Re-run `budget.py` and supersede this record if any of these happens:

- #36 merges with different device, capacitor or resistor quantities;
- the MiM unit count rises by 10 or more, or the unit geometry changes;
- a stress disposition ([#40](https://github.com/2AMLogic/sg13g2-charge-pump/issues/40))
  requires stacked devices, for example on `VOUT`;
- the #37 grid forces larger switches, drivers or banks;
- a reference, trim or test circuit is brought inside the macro;
- resistor values more than double in the #36 dividers (for example to
  cut shutdown current);
- the first floorplan shows a unit pitch, MOS factor or shared share above the
  values used here.

A re-estimate above 2.0 mm² needs a new record.

### Why this is not yet a bound

The arithmetic reproduces, but placement and routing are unverified. The only
[DRC record](../../layout/mim_parasitics/records/20261228-214500-4be62d2/findings.md)
covers one capacitor. It establishes neither the 54 µm array pitch nor the space
for power straps and guard rings, and only 0.146 mm² remains for error in them.

### How the area will be measured

On the eventual macro GDS, after DRC is clean and LVS matches: take the
axis-aligned bounding box of all drawn shapes on all layers of the macro top
cell. Report width × height against the 2.0 mm² planning estimate; a later
record sets the bound from that measurement. The top-level pad ring and the
external output capacitor are not part of that cell (row 10). Report the
drawn MiM area and the `MIM.gR` result next to it; a clean default DRC run does
not cover that recommendation.

## Stretch dispositions

A stretch value is kept only where recorded evidence leaves room beyond the
Target. The closed-loop evidence is two qualification points out of the grid,
(`tt`, 27 °C, 3.3 V, typical MiM) and (`ss`, 125 °C, 3.63 V, `cap_bcs`), with
a 10 nF, 0.05 Ω output capacitor, an ideal reference model and ideal bias
resistors, and both stress verdicts `INCOMPLETE`
([regulation study](../../design/regulation.md),
[measurements](../../sim/regulated/records/20261231/measurements.json)). That
circuit has no isolation switch. A dropped entry can return in a later record.

| Row | Disposition | Why |
|---|---|---|
| 2 Regulated output | Dropped | The settled means (4.974–5.027 V) use the reference's center value. DR-0001 cites about ±2.6 % for the trimmed candidate reference, ±130 mV at 5 V, so a band tighter than ±4 % is not supported. No use case asks for another voltage. |
| 3 Load current | Dropped | Closed-loop runs load 1 and 10 mA only. No record shows regulation above 10 mA, and row 3's 10 mA itself has no confirmed use case. |
| 4 Ripple | Dropped | At 10 mA the measured ripple is 33.7 mVpp nominal and **76.4 mVpp hot**, with 10 nF and 0.05 Ω. The hot value exceeds the 60 mVpp Target figure at that capacitor, and nothing was run at the row's 100 nF, 0–0.10 Ω. Skipped-pulse ripple cannot be scaled to it by capacitance ratio. |
| 5 Efficiency | Dropped | Measured at 10 mA: 54.2 % nominal and 55.8 % hot, with flying-plate parasitics and full clock and control power, below the 60 % Target. Nothing was measured at 5 mA (48.4 % at 1 mA). The ideal-clock study's 70 %+ values exclude driver and control power. |
| 6 Startup | Stays `OPEN` | 10 µs is not established by the recorded runs. See below. |
| 7a Shutdown current | Dropped | With an earlier revision of #36's isolation fitted, its [earlier replay](https://github.com/2AMLogic/sg13g2-charge-pump/blob/d896824c7fa716d22f6588edc614f5e738a754db/sim/isolation/records/20261231-111624-607b1a6.md) reports **2.2–2.8 µA at 27 °C**, above the 1 µA Target; the latest record at that revision has no rows in this table. The sub-nA figure of #35 is for a circuit without isolation. |
| 10 Area | Dropped | The estimate already uses all but 7.9 % of the planning figure on assumed factors. A smaller stretch area would be a guess, and reducing MiM needs a circuit study. |

### Row 6 stretch

Candidate, **not set**: ≤ 10 µs from the 50 % point of the `EN` rise to the
first `VOUT` ≥ 4.80 V.

What the records show: `EN` rises from 0.30 to 0.35 µs. The output peak is above
4.80 V at 2.59 µs nominal (5.041 V) and at 2.52 µs in the hot half-step run
(5.083 V), so `VOUT` crossed 4.80 V within 2.27 µs of the 50 % point into 10 nF
and 0.05 Ω, at two points, without the isolator.

That does not establish the candidate. 1 nF needs only 4.8 nC to reach 4.80 V,
but the 10 mA steady-state rating does not bound clock-rail startup, isolator
turn-on or the first pump cycles at 2.97 V. #36's loaded-clock traces reach
about 5 V before their 8 µs event, but record no startup time.

To set it (#37): measure from the `EN` midpoint to the first crossing, with the
integrated isolator, no load, `VIN` settled, output discharged, 1 nF effective
at both ESR ends (0 and 0.10 Ω), all 45 PVT points × three MiM corners, with no
row 8 `FAIL` in the stress check. Time into the row 4 capacitor stays `OPEN`.

## Consequences

- Rows 5 and 7a: the current evidence misses their **Targets**. This record
  changes neither. #36 to #38 own them.
  - Efficiency: 54 % against 60 %.
  - Shutdown current: the 2.2–2.8 µA figure is **historical**, from an earlier
    isolation circuit. The pinned circuit (`d896824`) misses 1 µA on its own
    account: its always-connected 1.1 MΩ + 0.9 MΩ sense divider draws 1.815 µA
    at 3.63 V. The whole-block total needs a fresh run.
- Rows 6 and 10: the startup stretch and the area bound remain `OPEN`.
- Row 4: the hot ripple needs a run at the row's capacitor (#37).
- The `MIM.gR` excess needs a decision before layout is committed to these
  capacitor banks.

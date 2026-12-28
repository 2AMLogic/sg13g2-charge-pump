# DR-0002: Operating limits for SG13G2 terminal pairs

**Status: proposed**
**Date:** 2026-12-28
**Issue:** #11. Cross-reference for #1 ([DR-0001, PR #13](https://github.com/2AMLogic/sg13g2-charge-pump/pull/13)).
**Changes:** no spec row, bound, `soa_limits.json` entry or checker verdict.
**Reviews needed:** EE and market. It proposes acceptance criteria for
unresolved bounds, so its class is unclear ([`CLAUDE.md`](../../CLAUDE.md)).

## Finding

The sources checked give an operating bound for **gate-to-source voltage only**,
each at one temperature. Every other pair stays `OPEN`. No circuit was designed
or simulated for this record; the only simulation is the single-device probe of
the model warnings below.

## Sources checked

All from IHP-Open-PDK v0.3.0 (`ihp-sg13g2/`, pinned by `sim/pdk.json`).

| Id | Source | What it gives |
|---|---|---|
| PS | [`libs.doc/doc/SG13G2_os_process_spec.pdf`](https://github.com/IHP-GmbH/IHP-Open-PDK/blob/v0.3.0/ihp-sg13g2/libs.doc/doc/SG13G2_os_process_spec.pdf), Rev. 1.2 (2023-12-20), all 26 pages; page numbers are the printed ones. sha256 `974d5058…` | `VGS` bounds, breakdown values, measurement conditions. The copy on the upstream `dev` branch was byte-identical on 2026-12-28 |
| LR | `libs.doc/doc/SG13G2_os_layout_rules.pdf`, Rev. 0.4 (2024-12-19), text searched for voltage, breakdown, punchthrough and latch-up | No voltage rating found. Minimum HV gate lengths 0.45 µm (NMOS, Gat.a3) and 0.40 µm (PMOS, Gat.a4); spacing notes against punchthrough |
| HV | `libs.tech/ngspice/models/sg13g2_moshv_parm.lib`, `sg13g2_moshv_mod.lib`, `cornerMOShv.lib` | Warning thresholds, a header voltage |
| LV | `sg13g2_moslv_parm.lib`, `sg13g2_moslv_mod.lib` (same directory) | The same for LV |
| PSP | `libs.tech/verilog-a/psp103/PSP103_module.include` | What the warnings compare |
| DIO | `libs.tech/ngspice/models/diodes.lib`, `capacitors_mod.lib` | Isolation junction models; `cap_cmim` model |

"Not found" below means not found in these. It does not show that IHP holds no
such limit.

## Cross-reference for #1

`B` = sourced operating bound. `OPEN` = no operating limit found. Check names
are those of [`sim/harness/soa_limits.json`](../../sim/harness/soa_limits.json).

### MOS devices

| Check | HV NMOS | HV isolated NMOS | HV PMOS | LV NMOS | LV PMOS |
|---|---|---|---|---|---|
| Checker device | `sg13_hv_nmos` | `sg13_hv_nmos` + `isolbox` | `sg13_hv_pmos` | `sg13_lv_nmos` | `sg13_lv_pmos` |
| `vgs`, at the stated temperature | **B1** | **B2** | **B3** | **B4** | **B5** |
| `vgs`, any other temperature | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |
| `vgd` | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |
| `vgb` | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |
| `vds` | `OPEN` (E1) | `OPEN` (E2) | `OPEN` (E3) | `OPEN` (E4) | `OPEN` (E5) |
| `bs_reverse`, `bd_reverse` | `OPEN` (E6) | `OPEN` (E7) | `OPEN` (E6) | `OPEN` (E6) | `OPEN` (E6) |
| `bs_forward`, `bd_forward` | `OPEN` | `OPEN` | `OPEN` | `OPEN` | `OPEN` |
| `well_reverse`, `well_forward` (n-well to substrate) | no n-well | see next table | `OPEN` | no n-well | `OPEN` |

The LV isolated NMOS (`sg13_lv_nmos` + `isolbox`) takes the LV NMOS column,
with bound B6 and breakdown PS §2.3 (p. 8–9).

The bounds, with their conditions:

| Id | Bound | Device and polarity as written | Temperature | Gate length | Locator |
|---|---|---|---|---|---|
| B1 | `VGS` ≤ 3.3 V ("Maximum") | HV-NMOS | 27 °C | ≥ 0.6 µm | PS §2.4, p. 9 |
| B2 | `VGS` ≤ 3.3 V ("Maximum") | HV-iNMOS | 27 °C | ≥ 0.6 µm | PS §2.6, p. 10 |
| B3 | `VGS` ≤ 3.3 V ("Maximum") | HV-PMOS | 27 °C | ≥ 0.5 µm | PS §2.5, p. 9 |
| B4 | `VGS` ≤ 1.65 V | NMOS | 125 °C | none stated | PS §2.1, p. 7 |
| B5 | `VGS` ≤ 1.65 V | PMOS | 125 °C | none stated | PS §2.2, p. 8 |
| B6 | `VGS` ≤ 1.65 V | iNMOS | 125 °C | none stated | PS §2.3, p. 8 |

Conditions that apply to all six:

- **Sign.** PS writes `VGS ≤ …` with no absolute value, for PMOS too. Reading it
  as a bound on the magnitude, in both directions, is this project's reading.
- **No lifetime, duty cycle or transient duration** is stated.
- **Temperature.** PS §1.2 (p. 6) says measurements are typically made at 27 °C
  and coefficients cover −40 to 125 °C. It does not extend the `VGS` bounds. The
  checker therefore reports an in-range HV value away from 27 °C, or LV value
  away from 125 °C, as `OFF_TEMPERATURE`, so the report is `INCOMPLETE`. A
  value over the number is `FAIL` at any temperature; that is the project's
  conservative choice, not a sourced bound.
- **Short gates.** Layout rules allow HV gates shorter than the lengths above
  (LR). No `VGS` bound is stated for them. The checker reports them `FAIL`,
  again a project choice.

Breakdown values. None is an operating limit:

| Id | Published value | Measurement condition | Locator |
|---|---|---|---|
| E1 | `BVDSS` min 5.3 V | `VGS` = `VBS` = 0, 100 pA/µm (A.f2, p. 22) | PS §2.4, p. 9 |
| E2 | `BVDSS` min 5.2 V | as E1 | PS §2.6, p. 10 |
| E3 | `BVDSS` −5.3 V (the smaller magnitude printed; −6.3 V is the other) | as E1, −100 pA/µm | PS §2.5, p. 10 |
| E4 | `BVDSS` min 2.0 V | `VGS` = `VBS` = 0, 10 nA/µm (A.f1, p. 22) | PS §2.1, p. 8 |
| E5 | `BVDSS` −2.2 V (the smaller magnitude printed; −2.9 V is the other) | as E4, −10 nA/µm | PS §2.2, p. 8 |
| E6 | Junction breakdown 12 V (−12 V for PMOS), one figure with no minimum | 1 mA/cm², S/D-to-body diode surrounded by STI (A.f3, p. 22) | PS §2.1, §2.2, §2.4, §2.5 |
| E7 | none: PS §2.6 lists no junction breakdown | — | PS p. 10 |

**Measurement conditions are not ratings.** PS characterises HV current,
off-current and DIBL at 3.3 V `VDS` (A.b2, A.c2, A.d2) and LV ones at 1.2 V.
These show a bias used in test, not a limit for operation over time.

**Header voltages.** Line 52 of the HV parameter file reads "Maximum
drain-source voltage: 3.3", and of the LV file 1.5. The header gives no unit,
temperature, lifetime or basis. This record reads it as the voltage class of the
characterised device and leaves `vds` `OPEN`.

### Well, isolation and capacitor checks

| Structure | Checker check | Direction (anode → cathode) | Result | Evidence and what is missing |
|---|---|---|---|---|
| n-well to substrate (PMOS) | `well_reverse` | n-well above substrate | `OPEN` | No operating or breakdown value in PS for this junction |
| | `well_forward` | substrate above n-well | `OPEN` | No forward-bias limit |
| Isolated p-well to n-well ring / buried n-layer (`dpwdnw`) | `isolbox.isosub_nwell_reverse` | n-well above isolated p-well | `OPEN` | DIO model has `bv` = 9.7, a fit parameter with no rating basis |
| | `isolbox.isosub_nwell_forward` | isolated p-well above n-well | `OPEN` | No forward-bias limit |
| Buried n-layer to substrate (`ddnwpsub`) | `isolbox.sub_nwell_reverse` | n-layer above substrate | `OPEN` | DIO model `bv` values differ by component (13.54 to 94.7, some geometry-dependent); none is a rating |
| | `isolbox.sub_nwell_forward` | substrate above n-layer | `OPEN` | No forward-bias limit |
| `cap_cmim` | `plate` | either polarity | `OPEN` | PS §2.12 (p. 13): breakdown min 15 V at 1 pA/µm², bottom plate at 0 V, forced into the top plate (A.y, p. 24). The −10 to +10 V of A.ah (p. 24) is the range of a voltage-coefficient measurement, not a rating. No lifetime (dielectric wear-out) data |

The checker also carries resistor and antenna-diode checks. They are all `OPEN`
and this record does not change them.

## Model warning thresholds

| Threshold | Internal quantity | HV card | LV card | PS operating bound | Status |
|---|---|---|---|---|---|
| `VGS_MAX` | gate − source | 3.0 V | 1.6 V | 3.3 V (27 °C) / 1.65 V (125 °C) | Disagrees with PS; unexplained |
| `VGD_MAX` | gate − drain | 3.0 V | 1.6 V | none | Unexplained |
| `VGB_MAX` | gate − body | 3.0 V | 1.6 V | none | Unexplained |
| `VDS_MAX` | drain − source | 3.0 V | 1.6 V | none | Unexplained; also differs from the header 3.3 / 1.5 |
| `VDB_MAX` | drain − body | 1.6 V | 1.6 V | none | Unexplained; junction figure is 12 V (E6) |
| `VSB_MAX` | source − body | 1.6 V | 1.6 V | none | Unexplained; junction figure is 12 V (E6) |

**3.0 V against 3.3 V: unresolved.** No file checked says how the thresholds
were chosen, what temperature or lifetime they assume, or whether they are
ratings, derated ratings or placeholders. The upstream `dev` HV parameter file
carried the same numbers on 2026-12-28. Two readings, neither established:

- A margin below the rating. But 3.0 / 3.3 = 0.91 and 1.6 / 1.65 = 0.97, so no
  single derating rule gives both.
- HV `VDB` and `VSB` = 1.6 V were carried over from the LV card, which uses
  1.6 V everywhere. This is an inference from the matching number only.

They are not adopted as bounds, and they are not dismissed.

**What an enabled warning establishes.** PSP103 compares the magnitude of each
quantity above with the card's number when `SWSOA` > 0 and prints the instance
and value. A message shows that the model saw a bias above that number at one of
its evaluations. It does not show that an operating limit was exceeded. The
quantities are those of the model's internal nodes. Messages repeat per
evaluation, so their count is not a count of violations. Whether unconverged
solver iterates in a transient can print was not tested.

**What silence establishes.** With the default (`SWSOA = 0`, set by both
`…_mod.lib` files): nothing, the comparison is skipped. With it enabled: only
that no evaluation saw a MOS magnitude above the card's numbers. It says nothing
about time or temperature ratings, forward against reverse bias, the n-well to
substrate or isolation junctions, capacitors, resistors or diodes.

**Probe** (ngspice 47, PDK v0.3.0 OSDI, `mos_tt`, 27 °C, one `op` per case,
`w` = 1 µm, `l` = 0.6 µm; voltages are G, D, S, B):

| Case | Device and bias | `SWSOA=1` placed | Messages |
|---|---|---|---|
| default | HV NMOS 3.2, 0, 0, 0 | not set | none |
| before | same | before the `.lib` lines | **none**: the library's `SWSOA = 0` wins |
| after | same | after the `.lib` lines | `Vgs`, `Vgd`, `Vgb` over 3 |
| under | HV NMOS 2.9, 0, 0, 0 | after | none |
| body | HV NMOS 0, 1.7, 1.7, 0 | after | `Vsb`, `Vdb` over 1.6 |
| forward, under | HV NMOS 0, 0, −0.7, 0 | after | none; 0.7 V is below the 1.6 threshold, so this says nothing about forward bias |
| forward, over | HV NMOS 0, 0, −1.7, 0 | after | `Vsb = −1.7` over 1.6: a forward bias is flagged on magnitude alone |
| PMOS | HV PMOS −3.2, 0, 0, 0 | after | `Vgs`, `Vgd`, `Vgb` over 3 |
| LV | LV NMOS 1.63, 0, 0, 0 | after | over 1.6, although under PS 1.65 |

The deck for the `after` case, with `M` replaced by the PDK's `libs.tech/ngspice` path:

```
probe
.control
pre_osdi M/osdi/psp103.osdi
.endc
.lib M/models/cornerMOShv.lib mos_tt
.lib M/models/cornerMOSlv.lib mos_tt
.param SWSOA=1
Vg g 0 3.2
Vd d 0 0
X1 d g 0 0 sg13_hv_nmos w=1u l=0.6u
.temp 27
.op
.end
```

## Proposed acceptance criteria for unresolved rows

**Not in force.** These are screening numbers for the operator and reviewers to
accept, change or reject. None is a published limit and none goes into
`bound_v`: each check keeps its `OPEN` or `OFF_TEMPERATURE` verdict, and the
report stays `INCOMPLETE`. A screen result is reported beside the verdict, never
as `PASS`.

| Rows | Proposed screen, on every sample of every transient | Reasoning, and its weakness |
|---|---|---|
| `vgs` away from the stated temperature | ≤ 3.3 V HV, ≤ 1.65 V LV, −40 to 125 °C | Same number, extended without evidence. The LV number is stated hot and the HV number at 27 °C only, so HV at 125 °C is the weaker case |
| `vgd`, `vgb` | the `vgs` number | Same gate oxide. Ignores field distribution and drain-side stress |
| `vds` | ≤ 3.3 V HV, ≤ 1.5 V LV | The header voltage. Forces stacking wherever a node near 5 V appears across one device |
| `bs_reverse`, `bd_reverse` | ≤ 3.3 V HV, ≤ 1.5 V LV | Same voltage class. Far below E6, but the class was not stated for junctions |
| All forward-bias checks | ≤ 0.3 V | The sibling `sky130-charge-pump` checker's convention. The `gf180-charge-pump` design does not meet it |
| `well_reverse`, `isolbox` reverse, `plate` | **no number proposed** | A 5 V class output puts about 5.2 V across some of these. Nothing sourced supports a number above the 3.3 V class or justifies holding wells to it. Needs IHP data or a written risk acceptance per node |

In addition, every HV peak above 3.0 V (`vgs`, `vgd`, `vgb`, `vds`) or 1.6 V
(body pairs), and every LV peak above 1.6 V, is listed in the report as over the
model warning threshold. This is a flag, not a failure.

## Operator decisions needed

1. **Ask IHP** (external contact is an operator action). Questions:
   the operating limits and their temperature, lifetime and duty-cycle basis for
   `VGD`, `VGB`, `VDS`, each junction, forward injection and the MIM; whether
   `VGS` 3.3 V holds from −40 to 125 °C and 1.65 V below 125 °C; what the six
   thresholds and the header voltages mean.
2. **Until an answer arrives**, may design work use the screens above? This
   record recommends yes, for design only.
3. **Before tape-out**, any row still `OPEN` needs either a sourced limit or an
   explicit, reviewed risk acceptance naming the node, peak and duration. A
   screen alone is not proposed as sufficient.

## Consequences

- No stress report can be `PASS` while these rows are `OPEN`.
- `soa_limits.json` and the checker are unchanged. Implementing the screen
  column and threshold flags, if accepted, is follow-up work.
- Ratifying this record accepts its source mapping. It accepts a screen only if
  the status line says so.

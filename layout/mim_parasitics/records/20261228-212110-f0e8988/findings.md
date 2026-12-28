# cap_cmim plate parasitics, record 20261228-212110-f0e8988

**Supersedes `20261228-210147-311f6bd`**, which stays as written. Why:

- Its RF comparison took the magnitude of the transfer currents. At 1 GHz the top-to-substrate term is negative (`cap_typ`: -0.025614 fF, published as +0.026), so the terms did not add to the both-driven value, and `cdev` in its `record.json` was biased low by twice that magnitude. The terms here are signed, and the runner checks bottom + top = both at every frequency and corner.
- Its native DRC result was accepted on an empty violation map alone. The PDK runner can lose a table worker and still exit 0. The runner now fails on a logged worker exception or if the rule categories differ from `inputs/native_drc_rules.json`.

The extracted capacitances and selected ratios are unchanged.

**Extracted estimate** from klt's curated `sg13g2` parasitic deck (nominal interconnect corner). Not silicon data, not a field solver, no efficiency claim.

## Provenance

- klt 0.10.14 (pin `06e558f074904665748c3c4c62f544a0a5dba083`, run via `uvx`), deck hash in `record.json`; IHP-Open-PDK v0.3.0; ngspice 47; native DRC with klayout 0.30.12.
- Exact klt commands are in `record.json` (`commands`). Runner: `layout/mim_parasitics/run.py` at `f0e8988`.

## Layout

One 50 x 50 um `MIM` top plate; `Metal5` bottom plate with 0.6 um enclosure; 39 x 39 `Vmim` (0.42 um, 1.26 um pitch) under a `TopMetal1` plate, following the PDK `cmim` PCell (which klt could not load headless: its `cni` shim is absent from this install). Feeds are 5 um wide and 10 um beyond the plate: bottom on `Metal5` to the left, top on `TopMetal1` to the right. `under_route` adds one `Metal4` strip, 30 um wide (x = 10..40), running under the whole plate and 10 um past each edge. It overlaps 30 x 51.2 um = 1536 um2 of the 2621 um2 bottom plate (59 %), is its own net `ROUTE`, and connects to neither plate. 30 um is the widest the PDK allows without slits.

Why 50 um: inside `cap_rfcmim`'s 7..75 um range, below the 5625 um2 MiM limit, a few pF (3.758 pF) as a plausible bank unit. The bank is not designed yet, so this size is an assumption.

## DRC

| layout | curated `klt drc --deck sg13g2` | native PDK deck |
|---|---|---|
| bare | clean | no violations |
| under_route | clean | no violations |

- Curated: 239 foundry rules listed as unenforced; see `*.drc.json` `coverage`.
- Native: `run_drc.py --run_mode=flat --no_density` (FEOL, BEOL, maximal set, offgrid; 862 rule categories, `*.native.lyrdb`), including MIM.a to MIM.h. **Not run**: density and antenna (chip-level).
- Negative control `negative_mim_c` (Metal5 enclosure 0.5 um): MIM.c fires.
- Neither deck was seen to apply size, spacing or enclosure rules to `Vmim` (129/0). Checked against the published dimensions instead (test `layout/tests`): cut 0.42 (TV1.a 0.42), space 0.84 (TV1.b min 0.42), MiM enclosure 0.85 (MIM.d 0.36), TopMetal1 enclosure 0.42 (TV1.d 0.42), Metal5 enclosure 1.45 (TV1.c 0.1).

Extraction shows exactly one `cap_cmim`, 3758.0 fF, between distinct nets `PLUS` and `MINUS`.

## Extracted capacitances (fF)

Substrate reference is the deck's synthesized global `vsubs` (tied to ground by 1e12 ohm in the netlist, treated as AC ground). No substrate tap is drawn.

| term | bare | under_route |
|---|---|---|
| device, plate to plate (PDK area + perimeter value) | 3758.0 | 3758.0 |
| extra TopMetal1/Metal5 coupling outside the MiM | 0.128 | 0.128 |
| bottom (Metal5) to substrate | 25.230 | 14.269 |
| top (TopMetal1) to substrate (**overstated**, below) | 22.108 | 22.108 |
| bottom to route | n/a (no route) | 103.258 |
| top to route | n/a (no route) | not modelled (non-adjacent levels; no element emitted) |
| route to substrate | n/a (no route) | 11.255 |

Effective shunt as a fraction of 3758 fF, other plate at AC ground:

| plate | case | route termination | shunt fF | ratio |
|---|---|---|---|---|
| bottom | bare | n/a | 25.23 | 0.671 % |
| bottom | under_route | AC ground | 117.53 | **3.127 %** |
| bottom | under_route | floating (series with route-substrate) | 24.42 | 0.650 % |
| top | either | either | 22.11 | **0.588 %** |

The floating row is calculated from the table above: 14.269 + 103.258 x 11.255 / (103.258 + 11.255).

## Deck limitations

- **Top plate**: the value equals area x 5.649 aF/um2 + perimeter x 37.383 aF/um of *all* TopMetal1, although nearly all of it lies over the Metal5 bottom plate, which shields it. Physically only fringe and the feed past the plate reach substrate; a hand estimate for that feed alone (not an extraction) is 1.2 fF. [klayout-tools#11781](https://github.com/2AMLogic/klayout-tools/issues/11781).
- Vertical coupling only between adjacent metals; no fringe shielding; lateral coupling not requested; the MIM layer itself is not a conductor in the parasitic model.
- First-order coefficients transcribed from the PDK's Magic tech file; nominal only, no interconnect corners.
- `klt gen cap_array` draws a different top contact than the PDK device, so the layouts are drawn with `klt draw`: [klayout-tools#11782](https://github.com/2AMLogic/klayout-tools/issues/11782).

## Comparison with `cap_rfcmim` (same w = l = 50 um, wfeed = 5 um)

`cap_typ`, ngspice AC, `bn` at AC ground (`rfcmim.*.log`; `cap_bcs`/`cap_wcs` change only the device capacitance).

| terminal condition | 1 MHz (low-frequency limit) | 100 MHz | 1 GHz | extracted bare | extracted under_route |
|---|---|---|---|---|---|
| bottom driven, top grounded | 25.84 fF | 25.83 fF | 25.23 fF | 25.23 fF | 117.53 fF |
| top driven, bottom grounded | 0.001 fF | 0.001 fF | -0.026 fF | 22.11 fF | 22.11 fF |
| both driven | 25.84 fF | 25.83 fF | 25.20 fF | 47.34 fF | 139.64 fF |

- **Bottom, bare**: agrees within 2.4 %. In the RF network the path is `Cox` (25.84 fF) in series with `Csub` (77.9 fF) in parallel with `Rsub` (about 500 ohm). `Rsub` shorts `Csub` at these frequencies, leaving `Cox`. The extractor gets its number from Metal5 area and perimeter coefficients. The agreement is between two models, not a measurement, and the RF device is drawn with its own PWell.block and substrate ring, which these layouts do not have.
- **Top**: the RF model has no top-to-substrate element beyond a 1 aF initial-condition capacitor. The 22.11 fF is the extractor's missing shielding.
- **Under-route**: `cap_rfcmim` has no notion of routing below the device.

## Selected values

`plate_parasitics.spice` takes the under_route case with the route at AC ground: bottom 3.127 %, top 0.588 %. It is conservative relative to bare, but **not** an upper bound (59 % route coverage). Scaling the route term to full coverage would be a calculation, not an extraction. `demo.log` shows a `cap_cmim` alone drawing no shunt and, with the subcircuit, 117.53 fF (bottom) and 22.11 fF (top), once each.

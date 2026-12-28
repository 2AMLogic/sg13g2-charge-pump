# cap_cmim plate parasitics

Extracted estimate of one 50 x 50 um `cap_cmim` unit, bare and with a `Metal4` route underneath.

- **Use in a schematic deck**: `.include` [`plate_parasitics.spice`](plate_parasitics.spice) and add `xpar plus minus sub mim_plate_par m=<units>` next to each `cap_cmim` bank. Never with `cap_rfcmim` or an extracted netlist.
- **Evidence**: `records/<id>/findings.md`. Records are append-only.
- **Inputs**: `inputs/*.json` (`klt draw`); `negative_mim_c` is the DRC negative control.

Re-run (needs the PDK per `sim/README.md`, `uv`, `klayout`, `ngspice`), from the repository root, with the klt pinned in `../toolchain.json`:

```
python3 layout/mim_parasitics/run.py --klt "uvx --from git+https://github.com/2AMLogic/klayout-tools@06e558f074904665748c3c4c62f544a0a5dba083 klt"
python3 -m unittest discover -s layout/tests
```

A run fails if its extraction disagrees with `plate_parasitics.spice`. Changing the selected values means a new record and an edit to that file naming it.

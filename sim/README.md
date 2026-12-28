# sim

Testbenches and PVT corner results (ngspice). `harness/` is the sim-harness core (see [harness/README.md](harness/README.md)).

## SG13G2 setup

- PDK: IHP-Open-PDK v0.3.0, pinned in `toolchain.json`; paths and model files in `pdk.json`.
- Build the Verilog-A (OSDI) models once per install: `sim/tools/build-osdi.sh`. Check them: `sim/tools/build-osdi.sh --check`.
- Tests that need no PDK: `python3 -m unittest discover -s sim/tests`.

## Experiments

- [`smoke/`](smoke/testbench/tb.json): an HV NMOS, HV PMOS and `cap_cmim` bias deck that shows the models load. It is not the charge pump and says nothing about it.

From `sim/`:

```
python3 -m harness.cli run smoke --corners tt --subset-reason "<why>"
python3 -m harness.cli selftest smoke --corners ss,ff --nominal-only
```

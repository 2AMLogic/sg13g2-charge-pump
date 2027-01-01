# sim

Testbenches and PVT corner results (ngspice). `harness/` is the sim-harness core (see [harness/README.md](harness/README.md)).

## SG13G2 setup

- PDK: IHP-Open-PDK v0.3.0, pinned in `toolchain.json`; paths and model files in `pdk.json`.
- Build the Verilog-A (OSDI) models once per install: `sim/tools/build-osdi.sh`. Check them: `sim/tools/build-osdi.sh --check`.
- Tests that need no PDK: `python3 -m pytest sim/tests`.

## Experiments

- [`smoke/`](smoke/testbench/tb.json): an HV NMOS, HV PMOS and `cap_cmim` bias deck that shows the models load. It is not the charge pump and says nothing about it.
- [`soa_planted/`](soa_planted/testbench/tb.json) and [`soa_control/`](soa_control/testbench/tb.json): the device-stress checker's live negative control and its control. An HV NMOS gate is driven to 3.6 V (0.3 V over its `VGS` bound) or, in the control, 3.0 V, beside an HV PMOS and a `cap_cmim`, under a supply ramp-up, a gate pulse and a ramp-down. The records under `records/` show the checker scoring real SG13G2 waveforms: `FAIL` on `xn` gate-source, peak 3.6 V at 2 µs, then no `FAIL` and `INCOMPLETE`. Neither is the charge pump.

- [`regulated/`](regulated/bench.py) runs the integrated doubler at nominal and its targeted stress corner, and compares regulation methods. [Circuit and results](../design/regulation.md)
- [`isolation/`](isolation/shutdown.py): shutdown, supply-loss and restart runs of the protected doubler on the batch fleet. [Circuit and results](../design/isolation.md)
- [`clock/`](clock/clock_bench.py): oscillator, non-overlap and drivers loading the doubler; see [`design/clock-generator.md`](../design/clock-generator.md).
- [`topology/`](topology/README.md): pump topologies with ideal clocks, stress-scored over PVT on the batch fleet.

From `sim/`:

```
python3 -m harness.cli run smoke --corners tt --subset-reason "<why>"
python3 -m harness.cli selftest smoke --corners ss,ff --nominal-only
python3 -m harness.cli run soa_control --corners tt --subset-reason "<why>"   # exits 1: INCOMPLETE is not a pass
```

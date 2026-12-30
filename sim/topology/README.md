# Topology comparison with ideal clocks (issue #5)

`topology_compare.py` runs the candidates in [`design/candidates/`](../../design/candidates/)
with ideal clocks and a limited clock rail, and scores every PDK device's
waveforms with [`../harness/soa.py`](../harness/soa.py). Records are in
[`records/`](records/), append-only. The reading of them is
[`design/topology-selection.md`](../../design/topology-selection.md).

```
python3 sim/topology/topology_compare.py build <workdir>
klt sim <workdir>/request.json -o <workdir>/out --wait-for-capacity 600 --report-out <workdir>/out/report.json
python3 sim/topology/topology_compare.py record <workdir>
```

`record` leaves a point `UNSCORED` unless the batch report shows the unit
passed and the worker's `<id>/unit.json` shows it ran this deck and these
included fragments, and wrote the `wave.dat` being scored. It states no output conclusion unless the client PDK is the
pinned one ([`../toolchain.json`](../toolchain.json)) and the worker's PDK
stamp comparison is `match`.

Point ids round the clock limit to one decimal: `vclk3.6` is the 3.63 V limit.

One deck per (candidate, clock limit, corner) covers startup, no load, 10 mA,
load release and shutdown in one transient; the checker scores each window on
its own samples. The decks go to the batch fleet as a `klt sim` deck list, so
this bench does not use `harness/cli.py`, whose runner is local only.

Waveforms (a few MB per deck) are not committed. The record holds their
sha256, the hashes of the inputs and every checker result, so it can be
regenerated but not re-scored from the repository alone.

`../harness/waveform.py` is the same file as in the branch for issue #8.

The [doubler sizing study](sizing.md) uses the selected candidate, with
independent input, clock and load meters, the five original baseline controls,
and a follow-up PVT and MIM sweep of the nominal finalists.

## Doubler sequencing study (issue #19)

On a batch submit host with the pinned PDK, use a fresh work directory.
The request contains one deck for each of eight sequences at the five
original corners and five finer-timestep repeats of the 2 ns VIN ramp.

```sh
python3 sim/topology/sequencing.py build <workdir>
klt sim <workdir>/request.json -o <workdir>/out --wait-for-capacity 600 --report-out <workdir>/out/report.json
python3 sim/topology/sequencing.py record <workdir>
```

The recorder compares the control to `20261229-074037-945ae83` within
1 mV for the two output means and each device peak in each original window.
It measures stress over the whole trace and separately from the event edge.
The 0.3 V forward-junction screen is exploratory. Signed terminal voltages
are interpolated linearly between solver samples to estimate total time
above a threshold. The record marks a lower limit when the final sample
still exceeds it. Units appear as `UNSCORED` when they are missing or unverifiable,
when the worker's PDK release differs from the pin or is unknown, or when two
samples are further apart than the deck's maximum step. Each scored unit's
ngspice version agrees with its waveform completion record and meets the minimum
major version in `sim/toolchain.json`. The JSON keeps that version per unit.
The reading is in [`design/topology-selection.md`](../../design/topology-selection.md).

Record `20261230-033117-c828d44-sequencing` supersedes
`20261230-025952-eda7830-sequencing`, which superseded
`20261230-024350-a52ee5e-sequencing` and before it
`20261230-022747-051bb92-sequencing`. The first recorder neither kept the
worker's PDK release nor checked sample gaps. The second did not read a
`SOURCES` worker stamp by the project's revision rule. The third did not check
each unit's ngspice version; all 45 units report 47 in the current record. The
three later records were made from the same batch job (`klt-sim-179d4b2b183f`),
collected again with `--attach`, and all 45 points' results are unchanged.
Their `client_klt_version` is that of the collecting client, not the submitting
one. The three older records retain only the batch-level ngspice version.

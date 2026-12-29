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

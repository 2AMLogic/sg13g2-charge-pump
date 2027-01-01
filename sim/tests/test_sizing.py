"""Meter and decision controls for the ideal-clock doubler sizing bench."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "topology"))

import sizing
import sizing_metrics as meter
from harness import pdk as pdk_module


def test_rectified_charge_integrates_the_zero_crossing():
    # -2 to +1 A over 3 s crosses zero at 2 s. The positive triangle is 0.5 C.
    assert meter.positive_charge([0, 3], [-2, 1]) == pytest.approx(0.5)
    assert meter.positive_charge([0, 3], [1, -2]) == pytest.approx(0.5)


def test_window_clips_both_boundaries_on_nonuniform_samples():
    t, v = meter.window([0, 2, 3, 6], {"out": [0, 4, 6, 12]}, 1, 5)
    assert t == [1, 2, 3, 5]
    assert v["out"] == pytest.approx([2, 4, 6, 10])
    assert meter.mean(t, v["out"]) == pytest.approx(6)
    with pytest.raises(ValueError):
        meter.window([0, 2], {"out": [0, 4]}, 1, 3)


def mock_pdk(tmp_path):
    config = json.loads((sizing.topology.SIM / "pdk.json").read_text())
    variant = config["default_variant"]
    return pdk_module.Pdk(
        name="sg13g2", path=tmp_path / variant, variant=variant, source="test",
        model_lib_rel=config["model_libs"]["mos"][0], osdi_rel=tuple(config["osdi"]),
        family_libs_rel=tuple((k, tuple(v)) for k, v in config["model_libs"].items()),
    )


def test_original_control_decks_are_byte_identical_to_the_record(tmp_path):
    refs = {p["id"]: p for p in json.loads(sizing.BASELINE.read_text())["points"]}
    points = sizing.sweep_points()
    controls = [p for p in points if p.control]
    assert len(controls) == 5
    assert len({p.name for p in points}) == 32
    for p in controls:
        text = sizing.compose(mock_pdk(tmp_path), p)
        assert hashlib.sha256(text.encode()).hexdigest() == refs[p.name]["deck_sha256"]


def test_grid_scales_matched_banks_and_has_all_cap_sections(tmp_path):
    size = sizing.Size(50, 150, 100)
    fragment = sizing.sized_fragment(size)
    assert fragment.count("cap_cmim w=50u l=50u m=150") == 2
    assert fragment.count("mim_plate_par m=150") == 2
    assert fragment.count("sg13_hv_nmos w=10u l=0.6u ng=1 m=50") == 2
    assert fragment.count("sg13_hv_pmos w=10u l=0.5u ng=1 m=125") == 2
    assert size.plate_area_mm2 == 0.75
    points = [p for mim in sizing.CAP_CORNERS for p in sizing.corner_points(size, mim)]
    assert len({p.name for p in points}) == 136
    fine, = (p for p in points if p.fine)
    assert fine.step_ns == sizing.Point(size).step_ns / 2
    for p in points:
        deck = sizing.compose(mock_pdk(tmp_path), p)
        assert f"cornerCAP.lib {p.mim}\n" in deck
        assert f"cornerMOShv.lib mos_{p.corner[0]}\n" in deck
        assert f"Vph ph 0 pulse(0 1 0 0.5n 0.5n 4.5n {p.period_ns:g}n)" in deck
        assert ".include plate_parasitics.spice" in deck


def signals(time):
    result = {name: [v] * len(time) for name, v in {
        "vin": 3.3, "out": 5.4, "a": 3.0, "b": 3.0, "clk": 0.0, "clkb": 0.0,
        "ivin": 0.011, "ipump": 0.010001, "iload": 0.010, "iaux": 1e-6,
    }.items()}
    # Alternating, equal source and sink charge with a crossing each interval.
    result["iclk"] = [(-1)**i * 0.024 for i in range(len(time))]
    result["iclkb"] = [-v for v in result["iclk"]]
    return result


def test_costs_each_phase_at_the_rail_and_measures_signed_charge():
    period = 20e-9
    t = [i * period/2 for i in range(33)]
    m = meter.loaded(t, signals(t), period=period, stop=t[-1], rail=3.0)
    assert m["phases"]["iclk"]["average_source_a"] == pytest.approx(0.006)
    assert m["phases"]["iclkb"]["effective_switched_f"] == pytest.approx(0.006*period/3.0)
    assert m["clock_w"] == pytest.approx(0.036)
    assert m["vin_w"] == pytest.approx(3.3 * 0.011)
    assert m["efficiency"] == pytest.approx(5.4 * 0.010 / (3.3 * 0.011 + 0.036))
    assert m["periodic_charge_error"] < 1e-12
    assert m["kcl_error"] < 1e-12
    assert not meter.exclusions(m, "INCOMPLETE")
    assert "device stress" in meter.exclusions(m, "FAIL")


def test_charging_cout_closes_kcl_but_fails_periodicity_and_drift():
    t = [i * 1e-8 for i in range(33)]
    v = signals(t)
    v["out"] = [5.0 + 1e5*t0 for t0 in t]
    v["ipump"] = [0.010001 + meter.COUT_F * 1e5] * len(t)
    m = meter.loaded(t, v, period=2e-8, stop=t[-1], rail=3.0)
    assert m["drift_v"] == pytest.approx(0.016)
    assert m["periodic_charge_error"] == pytest.approx(0.02)
    assert m["kcl_error"] < 1e-12
    assert set(meter.exclusions(m, "INCOMPLETE")) == {"unsettled", "charge balance"}


def test_ranking_cannot_admit_a_bad_meter_or_failed_control():
    def row(i, efficiency, excluded):
        size = sizing.SIZES[i]
        return {"id": size.name, "size": vars(size), "plate_area_mm2": size.plate_area_mm2,
                "control": False, "efficiency": efficiency, "ripple_vpp": 0.01, "excluded": excluded}

    rows = [row(0, 0.9, ["charge balance"]), row(1, 0.7, []), row(2, 0.8, []),
            {"control": True, "baseline_ok": True}]
    assert sizing.shortlist({"points": rows}) == [sizing.SIZES[2], sizing.SIZES[1]]
    rows[-1]["baseline_ok"] = False
    assert not sizing.shortlist({"points": rows})


def write_wave(path, t, columns):
    with path.open("w") as f:
        for i, at in enumerate(t):
            f.write(" ".join(f"{at} {v}" for v in (at, *(c[i] for c in columns))) + "\n")


def test_shutdown_spike_fails_stress_even_with_settled_loaded_output(tmp_path):
    p = sizing.Point(sizing.Size(100, 100, 50), corner=("ff", 125, 3.63))
    times = [i * 1e-8 for i in range(round(p.stop_ns / 10) + 1)]
    v = signals(times)
    v["b"][-1] = 9.0
    nodes = sizing.topology.plan("doubler")[1]
    wave = tmp_path / "wave.dat"
    write_wave(wave, times, [v[n] for n in (*nodes, *meter.CURRENTS)])
    row = sizing.score(wave, p)
    assert row["drift_v"] == pytest.approx(0)
    assert row["verdict"] == "FAIL"
    assert row["peak_abs_vgs_v"] == pytest.approx(6.0)
    statuses = {r["status"] for r in row["stress"]}
    assert {"FAIL", "OPEN", "OFF_TEMPERATURE"} <= statuses
    assert "device stress" in row["excluded"]


def measured_group(work, points, *, missing_waves=(), shutdown_spikes=None):
    """Synthetic worker files for the recorder contract, in pytest scratch only."""
    units = []
    refs = {r["id"]: r for r in json.loads(sizing.BASELINE.read_text())["points"]}
    _, nodes = sizing.topology.plan("doubler")
    for p in points:
        deck_hash = sizing.topology.sha(work / (p.name + ".cir"))
        units.append({"id": p.name, "status": "pass", "deck_sha256": deck_hash})
        if p in missing_waves:
            continue
        unit_dir = work / "out" / p.name
        unit_dir.mkdir(parents=True)
        wave = unit_dir / "wave.dat"
        if p.control:
            ref = refs[p.name]
            t = [i * 1e-8 for i in range(461)]
            v = signals(t)
            v["out"] = [ref["vout_no_load"] if at < 1.61e-6 else ref["vout_10mA"] for at in t]
            columns = [v[n] for n in nodes]
        else:
            # Regular half-periods fill the measured window. Include tstop for SOA.
            t = [i*p.period_ns*0.5e-9 for i in range(round(2*p.stop_ns/p.period_ns))]
            t.append(p.stop_ns * 1e-9)
            v = signals(t)
            if shutdown_spikes and p in shutdown_spikes:
                v["b"][-1] = shutdown_spikes[p]
            columns = [v[n] for n in (*nodes, *meter.CURRENTS)]
        write_wave(wave, t, columns)
        hashes = {"key": {"deck_sha256": deck_hash, "inputs": {s.name: sizing.topology.sha(s) for s in p.inputs}},
                  "output_sha256": {"wave.dat": sizing.topology.sha(wave)}}
        (unit_dir / "unit.json").write_text(json.dumps(hashes))
    environment = {"engine": "ngspice", "remote": {"provider": "aws-batch-fleet", "job_id": "test-only", "worker_environment": {
        "pdk_stamp_comparison": {"status": "match"}}}}
    (work / "report.json").write_text(json.dumps({"units": units, "environment": environment}))


@pytest.fixture
def small_study(tmp_path, monkeypatch):
    pdk = mock_pdk(tmp_path)
    pdk.path.mkdir()
    (pdk.path / ".fetched-version").write_text("0.3.0\n")
    size = sizing.Size(100, 100, 50)
    monkeypatch.setattr(sizing, "SIZES", (size,))
    monkeypatch.setattr(sizing, "PVT", (sizing.NOMINAL,))
    monkeypatch.setattr(sizing.topology, "CORNERS", (sizing.NOMINAL,))
    work = tmp_path / "work"
    sizing.study("build", work, pdk)
    measured_group(work / "sweep", sizing.sweep_points())
    sizing.study("corners", work, pdk)
    monkeypatch.setattr(sizing, "RECORDS", tmp_path / "records")
    return size, pdk, work


def test_build_shortlist_and_append_record_on_verified_synthetic_units(small_study):
    size, pdk, work = small_study
    for mim in sizing.CAP_CORNERS:
        measured_group(work / f"{size.name}_{mim}", sizing.corner_points(size, mim))

    sizing.study("record", work, pdk)
    path, = sizing.RECORDS.glob("*/points.json")
    record = json.loads(path.read_text())
    assert record["proposed"]["size"] == vars(size)
    assert record["proposed"]["fine_minus_nominal"] == dict(efficiency=0, ripple_vpp=0, peak_abs_vgs_v=0)
    assert record["sweep"]["points"][0]["baseline_ok"]
    for row in record["sweep"]["points"]:
        done = json.loads((work / "sweep/out" / row["id"] / "unit.json").read_text())
        assert row["wave_sha256"] == done["output_sha256"]["wave.dat"]
    summary = path.with_name("summary.md").read_text()
    assert "Driver load for issue #6" in summary
    assert "re-rendered" not in summary

    # An archived record keeps the renderer hash from collection on replay.
    source = "sim/topology/sizing_report.py"
    current_hash = sizing.topology.sha(sizing.topology.REPO / source)
    collection_hash = hashlib.sha256(b"earlier renderer").hexdigest()
    archived = {**record, "sources_sha256": {**record["sources_sha256"], source: collection_hash}}
    replay = sizing.markdown(archived)
    assert "re-rendered" in replay
    assert f"with `sizing_report.py` (SHA-256 `{current_hash}`)" in replay
    assert f"renderer used at collection (SHA-256 `{collection_hash}`)" in replay
    assert archived["sources_sha256"][source] == collection_hash

    # A rejected finalist is not proposed, but its measured load is still handed off.
    rejected = sizing.markdown({**record, "proposed": None})
    assert "No size proposal" in rejected and "not a proposed size" in rejected
    assert "test-only" in rejected  # job ID provenance

    coarse = sizing.Point(size)
    target = work / f"{size.name}_cap_typ" / "out" / coarse.name / "wave.dat"
    target.write_text(target.read_text() + "\n")
    group = sizing.collect(work / f"{size.name}_cap_typ", pdk, sizing.corner_points(size, "cap_typ"))
    assert "not the file the batch unit wrote" in group["points"][0]["unscored"]
    assert not sizing.summarize_corners(size, group["points"])["eligible"]

    report_path = work / "sweep" / "report.json"
    report = json.loads(report_path.read_text())
    report["environment"]["remote"]["worker_environment"]["pdk_stamp_comparison"]["status"] = "mismatch"
    report_path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="verified ngspice batch job"):
        sizing.collect(work / "sweep", pdk, sizing.sweep_points())


@pytest.mark.parametrize("missing_mims", [sizing.CAP_CORNERS, ("cap_bcs",)])
def test_record_reports_missing_stress_coverage(small_study, missing_mims):
    size, pdk, work = small_study
    for mim in sizing.CAP_CORNERS:
        points = sizing.corner_points(size, mim)
        measured_group(work / f"{size.name}_{mim}", points,
                       missing_waves=points if mim in missing_mims else ())

    sizing.study("record", work, pdk)
    path, = sizing.RECORDS.glob("*/points.json")
    record = json.loads(path.read_text())
    assert record["proposed"] is None
    summary = path.with_name("summary.md").read_text()
    measured = len(sizing.CAP_CORNERS) - len(missing_mims)
    assert f"Stress measured at {measured}/3 grid corners." in summary
    if measured:
        assert "Stress is unknown at the remaining grid corners." in summary
        assert "No device pair broke a published bound in the measured grid corners." in summary
    else:
        assert "Stress is unknown across the grid." in summary
        assert "No device pair broke a published bound" not in summary
        assert "Half-step repeat stress is unknown" in summary
        assert "Half-step repeat: UNSCORED." in summary


@pytest.mark.parametrize("coarse_fails", [False, True])
def test_record_separates_half_step_stress_failures(small_study, coarse_fails):
    size, pdk, work = small_study
    fine = sizing.Point(size, fine=True)
    coarse = sizing.Point(size, mim="cap_bcs")
    spikes = {fine: 9.0}
    if coarse_fails:
        spikes[coarse] = 8.0
    for mim in sizing.CAP_CORNERS:
        measured_group(work / f"{size.name}_{mim}", sizing.corner_points(size, mim),
                       shutdown_spikes=spikes)

    sizing.study("record", work, pdk)
    path, = sizing.RECORDS.glob("*/points.json")
    record = json.loads(path.read_text())
    assert record["proposed"] is None
    summary = path.with_name("summary.md").read_text()
    stress = summary.split("### Stress failures:", 1)[1].split("## Corner coverage", 1)[0]
    grid, repeat = stress.split("Half-step repeat", 1)
    assert "Stress measured at 3/3 grid corners." in grid
    assert fine.name not in grid
    if coarse_fails:
        assert "Grid corners with a published-bound violation: 1." in grid
        for device in ("xmn1", "xmn2"):
            assert f"| {device} | vgs | 1 | 5.0000 | `{coarse.name}` |" in grid
    else:
        assert "No device pair broke a published bound in the measured grid corners." in grid
        assert "| xmn" not in grid
    assert f"`{fine.name}` has stress verdict `FAIL`." in repeat
    for device in ("xmn1", "xmn2"):
        assert f"| {device} | vgs | 6.0000 |" in repeat
    assert f"`{size.name}_cap_typ`: 1/1 grid points scored, 0 FAIL, 1 INCOMPLETE." in summary
    assert "Half-step repeat: FAIL." in summary

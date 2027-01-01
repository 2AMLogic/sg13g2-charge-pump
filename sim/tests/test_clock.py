"""Measurement and deck helpers of the clock bench (no PDK needed)."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM / "clock"))

import clock_bench as cb  # noqa: E402

TIME = [i * 0.1 for i in range(101)]


def pulse(rise, fall, high=3.0, edge=0.5):
    return [high * max(0.0, min(1.0, (t - rise) / edge, (fall - t) / edge)) for t in TIME]


def test_gap_is_positive_when_one_phase_falls_before_the_other_rises():
    assert cb.gap(TIME, pulse(1, 4), pulse(5, 8), 0.3) == pytest.approx(1.1)


def test_gap_is_negative_when_the_phases_overlap():
    assert cb.gap(TIME, pulse(1, 6), pulse(5, 8), 0.3) == pytest.approx(-0.9)


def test_gap_without_edges_is_none():
    assert cb.gap(TIME, pulse(1, 4), [0.0] * len(TIME), 0.3) is None


def test_overlaps_reports_time_rail_and_common_voltage():
    volts = {"vdd": [3.0] * len(TIME), "clk": pulse(1, 6), "clkb": pulse(3, 8)}
    found = cb.overlaps(TIME, volts, 0.0, 10.0)
    assert found["time_s"] == pytest.approx(2.9, abs=0.15)
    assert found["max_rail_v"] == 3.0 and found["max_common_v"] == pytest.approx(3.0)
    volts["clkb"] = pulse(7, 9)
    assert cb.overlaps(TIME, volts, 0.0, 10.0) == {"time_s": 0.0, "max_rail_v": 0.0, "max_common_v": 0.0}


def test_complementary_control_cuts_both_feedbacks_only():
    text = cb.included("non_overlap")["clock.spice"]
    control = cb.complementary(text)
    changed = [(a, b) for a, b in zip(text.splitlines(), control.splitlines(), strict=True) if a != b]
    assert [b.split()[:3] for _, b in changed] == [["Xnora", "cka", "0"], ["Xnorb", "ckb", "0"]]
    with pytest.raises(ValueError):
        cb.complementary(control)


def test_every_clock_gate_is_long_enough_for_the_stated_bound():
    devices = cb.soa.inventory(*cb.included("non_overlap").values())
    for d in devices.values():
        if d.model.startswith("sg13_hv"):
            assert d.length_um >= (0.6 if d.model.endswith("nmos") else 0.5) - 1e-9, d.name
        assert not d.model.startswith("sg13_lv"), d.name


def test_grid_is_the_full_45_points():
    assert len(set(cb.CORNERS)) == 45


@pytest.mark.parametrize(("second_start", "window_start", "expected"), [(9.6, 8.5, 1.6), (6.4, 7, -1.6)])
def test_gap_ignores_incomplete_handovers(second_start, window_start, expected):
    time = [i / 10 for i in range(601)]

    def phase(start):
        offsets = [(t - start) % 20 for t in time]
        return [max(0, min(1, x / 0.4, (8.4 - x) / 0.4)) for x in offsets]

    a, b = phase(0), phase(second_start)
    assert cb.gap(time, a, b, 0.5, window_start, 47) == pytest.approx(expected)
    assert cb.gap(time, a, b, 0.5, window_start, 20) is None


def test_gap_requires_a_handover_even_when_edges_are_simultaneous():
    assert cb.gap([0, 1], [1, 0], [0, 1], 0.5) == 0
    assert cb.gap([0, 1, 2], [0, 1, 0], [0, 1, 1], 0.5) is None


def test_substep_overlap_and_common_voltage_with_clipped_window():
    time = [0, 0.25e-9]
    volts = {"vdd": [3, 3], "clk": [1, 0], "clkb": [0, 1]}
    assert cb.overlaps(time, volts, *time) == pytest.approx(
        {"time_s": 100e-12, "max_rail_v": 3, "max_common_v": 0.5}, rel=1e-12, abs=1e-18)
    assert cb.overlaps(time, volts, 100e-12, 115e-12) == pytest.approx(
        {"time_s": 15e-12, "max_rail_v": 3, "max_common_v": 0.46}, rel=1e-12, abs=1e-18)


def test_rising_rail_and_floor_clip_opposite_ends_of_one_sample():
    # clk = .08 + .12*t exceeds the floor after 1/6, and 10% of vdd until 4/9.
    volts = {"vdd": [0, 3], "clk": [0.08, 0.20], "clkb": [0.5, 0.5]}
    assert cb.overlaps([0, 1], volts, 0, 1) == pytest.approx(
        {"time_s": 4/9 - 1/6, "max_rail_v": 4/3, "max_common_v": 2/15})
    volts["clk"] = [0.1, 0.1]
    assert cb.overlaps([0, 1], volts, 0, 1)["time_s"] == 0


TYPICAL = ("tt", 27, 3.3)


def write_unit(work, deck, version="0.3.0"):
    """Flat clocks, nonzero feedback, and one overstressed pump gate."""
    unit_dir = work / "out" / deck["id"]
    unit_dir.mkdir(parents=True, exist_ok=True)
    circuit = work / deck["deck"]
    export = next(line for line in circuit.read_text().splitlines() if line.startswith("wrdata "))
    nodes = [token[2:-1] for token in export.split()[3:]]
    volts = {"vdd": 3, "vin": 3.3, "b": 7.3, "fba": 2.7, "fbb": 2.5}
    times = sorted({0, 1.2e-6, *cb.NO_LOAD, *cb.STEADY, 3e-6, cb.STOP_S})
    wave = unit_dir / "wave.dat"
    wave.write_text("".join(" ".join(f"{t} {v}" for v in [t, *(volts.get(n, 0) for n in nodes)]) + "\n"
                            for t in times))
    (unit_dir / "pdk-version.txt").write_text(version + "\n")
    outputs = {name: cb.topo.sha(unit_dir / name) for name in deck["outputs"]}
    key = {"deck_sha256": cb.topo.sha(circuit), "inputs": {n: cb.topo.sha(work / n) for n in deck["inputs"]}}
    (unit_dir / "unit.json").write_text(json.dumps({"key": key, "output_sha256": outputs}))
    return {"id": deck["id"], "status": "pass", "deck_sha256": key["deck_sha256"], "output_sha256": outputs}


@pytest.fixture
def local_run(tmp_path, monkeypatch):
    monkeypatch.setattr(cb, "find_pdk", lambda: SimpleNamespace(variant="ihp-sg13g2"))
    cb.build(tmp_path, "tt_27c_3.30v")
    decks = json.loads((tmp_path / "request.json").read_text())["decks"]
    report = {"backend": "local", "environment": {"engine": "ngspice", "engine_version": "47"},
              "units": [write_unit(tmp_path, deck) for deck in decks]}
    (tmp_path / "out/report.json").write_text(json.dumps(report))
    return tmp_path


def test_record_scores_the_wired_control_and_keeps_stalled_clocks(local_run):
    meta = cb.make_record(local_run)
    design, control = meta["points"]
    assert design["non_overlap"]["min_gap_s"] is control["frequency_hz"] is None
    for p, expected in ((design, [2.5, 2.7]), (control, [0, 0])):
        assert p["pdk_version"] == "0.3.0"
        done = json.loads((local_run / "out" / p["id"] / "unit.json").read_text())
        assert p["wave_sha256"] == done["output_sha256"]["wave.dat"]
        for window in p["windows"].values():
            peaks = {r["device"]: r["peak_v"] for r in window["results"] if r["check"] == "vgs"}
            assert [peaks["xnora.xn2"], peaks["xnorb.xn2"]] == expected
            assert window["verdict"] == "FAIL"
    text = cb.render(meta)
    assert "Both variants scored at 1 of 45 corners" in text
    assert "Scored 1 of 1 requested" in text
    assert "Smallest gap in operation: unavailable" in text
    assert "Lowest frequency: unavailable" in text
    assert f"| {control['id']} | unavailable | unavailable |" in text
    assert "| FAIL | FAIL | FAIL | FAIL | FAIL |" in text

    oscillating = dict(design, id="oscillating", frequency_hz=20e6,
                       non_overlap={**design["non_overlap"], "min_gap_s": 2e-9})
    lines = cb.extremes([design, oscillating])
    assert "- Lowest frequency: 20.000 MHz (`oscillating`)" in lines
    assert "- Smallest gap in operation: 2.000 ns (`oscillating`)" in lines


def test_record_refuses_a_stale_complementary_input(local_run):
    # The worker and its staged input agree, but the control should have its feedback cut.
    control = local_run / cb.VARIANTS["complementary"]
    control.write_bytes((local_run / "clock.spice").read_bytes())
    path = local_run / "out" / cb.point_id("complementary", TYPICAL) / "unit.json"
    done = json.loads(path.read_text())
    done["key"]["inputs"][control.name] = cb.topo.sha(control)
    path.write_text(json.dumps(done))

    _, point = cb.make_record(local_run)["points"]
    assert point["unscored"] == "batch unit ran other included files than these sources"


def test_record_refuses_a_changed_waveform(local_run):
    wave = local_run / "out" / cb.point_id("non_overlap", TYPICAL) / "wave.dat"
    with wave.open("a") as handle:
        handle.write("\n")

    point, _ = cb.make_record(local_run)["points"]
    assert point["unscored"] == "waveform is not the file the batch unit wrote"


@pytest.mark.parametrize("backend", ["local", "batch"])
def test_mismatch_without_job_id_withholds_extrema(local_run, backend):
    path = local_run / "out/report.json"
    report = json.loads(path.read_text())
    report["backend"] = backend
    report["environment"]["remote"] = {"worker_environment": {"pdk_stamp_comparison": {"status": "mismatch"}}}
    path.write_text(json.dumps(report))
    meta = cb.make_record(local_run)
    assert meta["job_id"] is None and meta["environment"]["backend"] == backend
    text = cb.render(meta)
    assert "worker PDK stamp comparison is mismatch" in text
    assert "Highest driver output" not in text and "Worst peak per device" not in text


def test_record_preserves_unverified_or_off_pin_execution_marker(local_run):
    stamp = local_run / "out" / cb.point_id("complementary", TYPICAL) / "pdk-version.txt"
    stamp.write_text("another-install\n")
    meta = cb.make_record(local_run)
    assert meta["points"][1]["pdk_version"] is None
    assert "recorded PDK version unknown" in cb.render(meta)
    assert "Highest driver output" not in cb.render(meta)
    deck = json.loads((local_run / "request.json").read_text())["decks"][1]
    path = local_run / "out/report.json"
    report = json.loads(path.read_text())
    report["units"][1] = write_unit(local_run, deck, version="0.2.0")
    path.write_text(json.dumps(report))
    assert "recorded PDK version 0.2.0 (pin 0.3.0)" in cb.render(cb.make_record(local_run))


def test_older_decks_without_a_marker_keep_stress_and_unknown_identity(local_run):
    request_file = local_run / "request.json"
    request = json.loads(request_file.read_text())
    report_file = local_run / "out/report.json"
    report = json.loads(report_file.read_text())
    report["units"] = []
    for deck in request["decks"]:
        deck["outputs"] = ["wave.dat"]
        circuit = local_run / deck["deck"]
        circuit.write_text("".join(line for line in circuit.read_text().splitlines(keepends=True)
                                   if "pdk-version.txt" not in line))
        report["units"].append(write_unit(local_run, deck))
    request_file.write_text(json.dumps(request))
    report_file.write_text(json.dumps(report))
    meta = cb.make_record(local_run)
    assert all(p["pdk_version"] is None and p["windows"] for p in meta["points"])
    assert "Highest driver output" not in cb.render(meta)


def test_missing_deck_counts_against_requested_variant(local_run, monkeypatch):
    # Exercise request reconciliation over all 90 decks. The terminal
    # measurements are already covered above and do not affect coverage.
    cb.build(local_run)
    request = json.loads((local_run / "request.json").read_text())
    report_file = local_run / "out/report.json"
    report = json.loads(report_file.read_text())
    missing = cb.point_id("non_overlap", TYPICAL)
    report["units"] = [write_unit(local_run, deck) for deck in request["decks"] if deck["id"] != missing]
    report_file.write_text(json.dumps(report))
    devices, nodes = cb.plan(cb.included("complementary"))
    wave = local_run / "out" / cb.point_id("complementary", TYPICAL) / "wave.dat"
    measurements = cb.score_point(wave, devices, nodes, TYPICAL)
    for window in measurements["windows"].values():
        window["results"] = []
    monkeypatch.setattr(cb, "score_point", lambda *args: measurements)
    meta = cb.make_record(local_run)
    assert len(meta["points"]) == 90
    text = cb.render(meta)
    assert "`non_overlap` requested 45 of 45 grid points. Returned 44. Scored 44 of 45 requested." in text
    assert "`complementary` requested 45 of 45 grid points. Returned 45. Scored 45 of 45 requested." in text
    assert "Both variants scored at 44 of 45 corners" in text
    assert f"| {missing} | UNSCORED: requested deck missing from report |" in text

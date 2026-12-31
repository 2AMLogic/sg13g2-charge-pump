"""Isolation topology, fault stimuli and discharge timing (issue #36)."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "isolation"))
import shutdown  # noqa: E402


def test_pump_switches_are_fed_only_through_the_isolator():
    devices = shutdown.soa.inventory(shutdown.regulated.circuit(shutdown.regulated.Case("n")))
    assert devices["xmn1"].nets[0] == devices["xmn2"].nets[0] == "vpump"
    drain, gate, source, body = devices["xmiso"].nets
    # Body on the pump side: the body diode cannot conduct vpump -> vin.
    assert (drain, source, body) == ("isod", "vpump", "vpump")
    on_vin = {name for name, d in devices.items() if {"vin", "isod"} & set(d.nets)}
    assert not {"xmn1", "xmn2", "xmp1", "xmp2"} & on_vin


def test_isolator_and_discharge_follow_the_undervoltage_comparator():
    devices = shutdown.soa.inventory(shutdown.regulated.circuit(shutdown.regulated.Case("n")))
    assert devices["xnonvin"].nets[1] == devices["xndisvin"].nets[1] == "uvok"
    assert devices["xusense"].nets[1] == "vsns" and devices["xuref"].nets[1] == "ref"


@pytest.mark.parametrize("run", list(shutdown.runs()), ids=lambda r: r.name)
def test_every_run_plans_an_inventory_with_the_protection(run):
    text, devices, nodes = shutdown.plan(run)
    assert {"xmiso", "xmoff", "xmdis", "xdhold", "xchold"} <= set(devices)
    assert set(shutdown.KEY_NODES) <= set(nodes)
    assert "Sdis" not in text  # no ideal discharge switch in any run


@pytest.mark.parametrize("case, high", [("clk_high", (0, 1)), ("clkb_high", (1, 0))])
def test_stopped_phase_override_reaches_both_drivers(case, high):
    text = shutdown.circuit(shutdown.Run(case, "tt27"))
    assert "XphaseA ckaf ya" in text and "XphaseB ckbf yb" in text
    assert f"v(stop)*{high[0]}" in text.split("Bcka")[1].splitlines()[0]
    assert f"v(stop)*{high[1]}" in text.split("Bckb")[1].splitlines()[0]


def test_settle_time_requires_staying_below_the_threshold():
    time = [0, 1, 2, 3, 4, 5]
    assert shutdown.settle_time(time, [5, 0.05, 2, 0.05, 0.01, 0], 0, 0.1) == 3
    assert shutdown.settle_time(time, [5, 0, 0, 0, 0, 1], 0, 0.1) is None


def test_phase_falls_keep_reviewed_timing_and_solver_steps():
    for name, (start, step) in shutdown.PHASE_FALLS.items():
        run = shutdown.Run(name, "ff-27-2.97")
        vin, en = shutdown.supplies(run)
        assert vin[-2:] == [(start, 2.97), (start + 0.025, 0)]
        assert en[-1] == (0.35, 2.5)
        assert run.event_us == start and run.maxstep_ns == step


def test_hot_rail_fall_keeps_the_preceding_shutdown():
    run = shutdown.Run("after_disable_fall", "ff-125-3.63")
    vin, en = shutdown.supplies(run)
    assert en[-2:] == [(8, 2.5), (8.01, 0)]
    assert vin[-2:] == [(200, 3.63), (200.01, 0)]
    assert run.stop_us > run.event_us == 200
    assert run.pvt == ("mos_ff", "cap_typ", 125, 3.63)


def test_restart_rejects_ramp_and_requires_opposite_phase():
    time = list(range(8))
    waves = {"vdd": [0.3, 0.6, 2, 2, 2, 2, 2, 2], "enable": [0, 0, 0, 2.5, 2.5, 2.5, 2.5, 2.5],
             "en": [0, 0, 2, 2, 2, 0, 2, 2], "clk": [0, 0.6, 2, 0, 2, 0, 0, 2],
             "clkb": [0, 0, 0, 2, 0, 2, 0, 0]}
    assert shutdown.clock_resume(time, waves, 0) is None
    for n, value in {"vdd": 2, "enable": 2.5, "en": 2, "clk": 0, "clkb": 2}.items():
        waves[n].append(value)
    assert shutdown.clock_resume(time + [8], waves, 0) == 7


@pytest.mark.parametrize("clamp", [(1.5e-6, False), (0.4e-6, True)])
def test_forward_leak_uses_output_terminal_and_checks_settling(clamp):
    terminal, settled = clamp
    time = [s * shutdown.US for s in (0, 25, 27.5, 30, 90, 100, 480, 490, 500)]
    zeros = [0] * len(time)
    waves = {"vhs": [terminal, terminal, terminal, terminal, 0.4e-6, 0.4e-6, 0.4e-6,
                     terminal, terminal],
             "viso": [0.07e-6] * len(time), "vdis": [0.05e-6] * len(time), "vdiv": zeros,
             "capout": zeros, "out": zeros, "vin": [3.3] * len(time)}
    result = shutdown.leakage(shutdown.Run(shutdown.FORWARD_LEAK_CASE, "tt27"), time, waves)
    assert result["windows"][0]["mean_a"] == pytest.approx(terminal)
    assert result["windows"][0]["isolation_mean_a"] == pytest.approx(0.07e-6)
    assert result["settled"] is settled


@pytest.mark.parametrize("bad", ["report-deck", "unit-deck", "missing-unit", "waveform", "coverage", None])
def test_record_verifies_output_before_scoring(tmp_path, bad):
    name = "vin_zero_noload_tt27"
    deck = tmp_path / f"{name}.cir"
    deck.write_text("planned deck")
    out = tmp_path / "out"
    run_dir = out / name
    run_dir.mkdir(parents=True)
    wave = run_dir / "wave.dat"
    wave.write_text("time v(out)\n0 0\n5e-10 0\n1e-9 0\n")
    if bad == "coverage":
        wave.write_text("time v(out)\n0 0\n7e-6 0\n14e-6 0\n")
    sha = shutdown.regulated.sha
    unit = {"id": name, "status": "pass", "engine_version": "47", "deck_sha256": sha(deck)}
    completion = {"key": {"engine_version": "47", "deck_sha256": sha(deck), "inputs": {}},
                  "output_sha256": {"wave.dat": sha(wave)}}
    if bad == "unit-deck":
        completion["key"]["deck_sha256"] = "old"
    if bad != "missing-unit":
        (run_dir / "unit.json").write_text(json.dumps(completion))
    if bad == "report-deck":
        unit["deck_sha256"] = "old"
    if bad == "waveform":
        wave.write_text("time v(out)\n0 99\n")
    if bad in {"report-deck", "unit-deck", "missing-unit", "waveform"}:
        with pytest.raises(ValueError, match="another deck|unit.json|waveform"):
            shutdown.verified_wave(tmp_path, out, unit, "planned deck", 46)
        return
    verified, provenance = shutdown.verified_wave(tmp_path, out, unit, "planned deck", 46)
    assert provenance["wave_sha256"] == sha(wave)
    if bad == "coverage":
        with pytest.raises(ValueError, match="sample gap"):
            shutdown.checked_trace(verified, ["out"], [], 0.5)
    else:
        time, waves = shutdown.checked_trace(verified, ["out"], [], 0.5)
        assert time[-1] == 1e-9 and max(waves["out"]) == 0


@pytest.mark.parametrize("missing", [True, False])
def test_record_requires_explicit_partial_coverage(tmp_path, monkeypatch, missing):
    run = shutdown.Run("vin_zero", "tt27")
    point = {"counts": {"FAIL": 1, "OPEN": 0, "OFF_TEMPERATURE": 0, "PASS": 0},
             "fail": [{"device": "xmn1", "check": "vgs", "peak_v": 3.4}],
             "max_hv_vgs": (3.4, "xmn1"), "screen": [],
             "at_event": {"out": 5}, "at_stop": dict.fromkeys(shutdown.KEY_NODES, 0)}
    if missing:
        point = {"unscored": "simulation unit missing"}
    monkeypatch.setattr(shutdown, "HERE", tmp_path)
    monkeypatch.setattr(shutdown, "find_pdk", lambda: SimpleNamespace(version="0.3.0"))
    monkeypatch.setattr(shutdown, "collect_units", lambda *_: ({}, {}, [], set(), {}))
    monkeypatch.setattr(shutdown, "runs", lambda: (run,))
    monkeypatch.setattr(shutdown.regulated, "CASES", ())
    monkeypatch.setattr(shutdown, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(shutdown, "score_run", lambda job: (job[0], point, []))

    if missing:
        with pytest.raises(SystemExit, match="1 of 1 planned traces are unscored.*--partial"):
            shutdown.record(tmp_path)
        assert not (tmp_path / "records").exists()
        shutdown.record(tmp_path, partial=True)
    else:
        shutdown.record(tmp_path)

    record, = (tmp_path / "records").glob("*.json")
    meta = json.loads(record.read_text())
    markdown = record.with_suffix(".md").read_text()
    assert meta["coverage"] == ("partial" if missing else "complete")
    if missing:
        assert "Partial record for diagnosis" in markdown
        assert "UNSCORED: simulation unit missing" in markdown
    else:
        assert "Partial record" not in markdown
        assert "| xmn1 / vgs | 3.4 |" in markdown


def test_regulation_stress_covers_every_device_after_disable():
    devices = shutdown.soa.inventory("XAdded out gate 0 0 sg13_hv_nmos w=10u l=0.6u")
    time = [0., 75e-6, 76e-6, 84e-6]
    waves = {"out": [0., 0., 0., 0.], "gate": [0., 0., 0., 3.4]}
    row, = [r for r in shutdown.stress_rows(devices, time, waves, 76e-6, 84e-6,
                                         corner="hot", temp_c=125) if r[2] == "vgs"]
    assert row[0] == "xadded"
    assert row[3:6] == row[6:9] == (shutdown.soa.FAIL, 3.4, 84e-6)


def test_hot_disabled_bias_screen_reports_absolute_and_relative_exceedances():
    dc_paths = ("vleft", "vright", "vtail", "vbleed", "vdiv", "vbias", "vgate", "vdrivebleed", "ref_iq")
    enabled = {n: {"mean_a": 1e-6} for n in dc_paths}
    disabled = {n: {"peak_abs_a": 1e-10} for n in dc_paths}
    disabled.update(vpass={"peak_abs_a": 1.95e-9}, venable={"peak_abs_a": 0.1e-9})
    enabled["ref_iq"]["mean_a"] = 1e-9
    point = {"bias": {"enabled": {"branches": enabled}, "disabled": {"branches": disabled}}}
    assert shutdown.regulated.disabled_bias_screen(point) == [
        "vpass: residual reached 1 nA", "ref_iq: residual reached 1% of active bias"]

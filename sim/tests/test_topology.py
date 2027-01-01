"""The topology comparison's decks and scoring (no PDK, no ngspice)."""

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "topology"))

import topology_compare as run  # noqa: E402
from harness import soa, waveform  # noqa: E402


@pytest.mark.parametrize("candidate", run.CANDIDATES)
def test_every_pdk_device_is_inventoried(candidate):
    devices, nodes = run.plan(candidate)
    calls = [line.split()[0].lower() for line in (run.FRAGMENTS / f"{candidate}.spice").read_text().splitlines()
             if line.startswith("X") and "mim_plate_par" not in line]
    assert sorted(devices) == sorted(calls)
    assert "out" in nodes


def test_isolated_candidate_scores_the_well_junctions():
    assert "isolbox" in {d.model for d in run.plan("iso_doubler")[0].values()}


@pytest.mark.parametrize("candidate", run.CANDIDATES)
def test_fragments_include_the_parasitic_and_do_not_copy_it(candidate):
    text = (run.FRAGMENTS / f"{candidate}.spice").read_text()
    assert len(re.findall(r"^XP\d .* mim_plate_par m=100$", text, re.M)) == 2
    for number in re.findall(r"mim_cpar_\w+ = (\S+)", run.PARASITICS.read_text()):
        assert number not in text


def write_wave(path, nodes, times, volts):
    path.write_text("".join(
        " ".join(f"{t!r} {v!r}" for v in [t, *(volts.get(n, 0.0) for n in nodes)]) + "\n" for t in times))


def grid(stop):
    return [stop * i / 460 for i in range(461)]


def test_score_point_reports_each_scenario(tmp_path):
    devices, nodes = run.plan("doubler")
    wave = tmp_path / "wave.dat"
    # b at 4 V against vin = 0: xmn1 sees 4 V gate-to-source.
    write_wave(wave, nodes, grid(run.STOP_S), {"b": 4.0, "out": 5.0})
    point = run.score_point(wave, devices, nodes, ("tt", 27, 3.3))
    assert set(point["windows"]) == set(run.SCENARIOS)
    assert point["vout_10mA"] == pytest.approx(5.0)
    assert all(w["verdict"] == soa.FAIL for w in point["windows"].values())
    assert ("xmn1", "vgs") in run.fails(point)


def test_score_point_refuses_a_truncated_run(tmp_path):
    devices, nodes = run.plan("doubler")
    wave = tmp_path / "wave.dat"
    write_wave(wave, nodes, grid(run.STOP_S / 2), {})
    with pytest.raises((soa.SoaError, waveform.WaveformError)):
        run.score_point(wave, devices, nodes, ("tt", 27, 3.3))


def fake_unit(tmp_path):
    """A work directory, its waveform, the report's unit entry and the worker's unit.json."""
    (tmp_path / "p.cir").write_text("deck\n")
    wave = tmp_path / "wave.dat"
    wave.write_text("0 0\n")
    sources = (run.PARASITICS, run.FRAGMENTS / "doubler.spice")
    unit = {"id": "p", "status": "pass", "deck_sha256": run.sha(tmp_path / "p.cir")}
    done = {"key": {"deck_sha256": unit["deck_sha256"], "inputs": {p.name: run.sha(p) for p in sources}},
            "output_sha256": {"wave.dat": run.sha(wave)}}
    return wave, unit, done


def verify(tmp_path, wave, unit, done):
    (tmp_path / "unit.json").write_text(json.dumps(done))
    return run.verify_unit(unit, tmp_path, "doubler", wave)


def test_verify_unit_accepts_the_bytes_the_worker_ran_and_wrote(tmp_path):
    wave, unit, done = fake_unit(tmp_path)
    assert verify(tmp_path, wave, unit, done) == done


@pytest.mark.parametrize("path", [("key", "inputs", "doubler.spice"),
                                  ("key", "inputs", "plate_parasitics.spice"),
                                  ("key", "deck_sha256"), ("output_sha256", "wave.dat")])
def test_verify_unit_refuses_stale_outputs(tmp_path, path):
    wave, unit, done = fake_unit(tmp_path)
    holder = done
    for key in path[:-1]:
        holder = holder[key]
    holder[path[-1]] = "0" * 64
    with pytest.raises(waveform.WaveformError):
        verify(tmp_path, wave, unit, done)


@pytest.mark.parametrize("key", ["key", "output_sha256"])
def test_verify_unit_refuses_a_unit_without_hashes(tmp_path, key):
    wave, unit, done = fake_unit(tmp_path)
    del done[key]
    with pytest.raises(waveform.WaveformError):
        verify(tmp_path, wave, unit, done)


def test_verify_unit_refuses_a_missing_unit_json(tmp_path):
    wave, unit, _ = fake_unit(tmp_path)
    with pytest.raises(waveform.WaveformError):
        run.verify_unit(unit, tmp_path, "doubler", wave)


@pytest.mark.parametrize("version,status,verified", [
    ("0.3.0", "match", True), ("0.3.0", "mismatch", False),
    ("0.3.0", "not_comparable", False), ("0.3.0", None, False), ("0.2.0", "match", False)])
def test_only_a_pin_verified_run_states_a_conclusion(version, status, verified):
    point = {"id": "p", "candidate": "doubler", "vclk_limit": 3.0, "process": "tt", "temp_c": 27, "vin": 3.3,
             "vout_no_load": 6.0, "vout_10mA": 5.8, "vout_10mA_min": 5.7,
             "windows": {s: {"verdict": soa.INCOMPLETE, "vout_max": 6.1, "results": []} for s in run.SCENARIOS}}
    environment = {"client_pdk_version": version,
                   "pdk_stamp_comparison": {"status": status} if status else None}
    text = run.render({"record_id": "r", "job_id": "j", "tran": run.TRAN, "environment": environment,
                       "sources_sha256": {}, "devices": {"doubler": {}}, "points": [point]})
    assert ("among the sets with no `FAIL`: 5.800 V" in text) is verified
    assert ("No conclusion is drawn" in text) is not verified

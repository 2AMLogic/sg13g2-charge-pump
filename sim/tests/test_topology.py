"""The topology comparison's decks and scoring (no PDK, no ngspice)."""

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

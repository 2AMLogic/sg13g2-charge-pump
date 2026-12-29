"""Measurement and deck helpers of the clock bench (no PDK needed)."""

import sys
from pathlib import Path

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
    text = (SIM.parent / "design/clock/clock.spice").read_text()
    control = cb.complementary(text)
    changed = [(a, b) for a, b in zip(text.splitlines(), control.splitlines(), strict=True) if a != b]
    assert [b.split()[:3] for _, b in changed] == [["Xnora", "cka", "0"], ["Xnorb", "ckb", "0"]]
    with pytest.raises(ValueError):
        cb.complementary(control)


def test_every_clock_gate_is_long_enough_for_the_stated_bound():
    devices = cb.soa.inventory(*(p.read_text() for p in cb.SOURCES))
    for d in devices.values():
        if d.model.startswith("sg13_hv"):
            assert d.length_um >= (0.6 if d.model.endswith("nmos") else 0.5) - 1e-9, d.name
        assert not d.model.startswith("sg13_lv"), d.name


def test_grid_is_the_full_45_points():
    assert len(set(cb.CORNERS)) == 45

"""Cycle boundaries on a stopped ring and source-to-load power accounting."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "regulated"))
import bench  # noqa: E402


def test_skip_integrates_complete_bursts_and_charges_all_input_power():
    t = list(range(10))
    w = {"en": [0, 2, 0, 0, 2, 0, 0, 0, 2, 0], "clk": [0] * 10, "vdd": [2] * 10,
         "out": [5] * 10, "vload": [0.01] * 10, "vin": [3] * 10, "vinput": [-0.02] * 10,
         "enable": [2] * 10, "venable": [-0.001] * 10}
    result = bench.load_window(t, w, bench.Case("skip"), (1, 9))
    assert result["window_s"] == [3.5, 7.5]
    assert result["cycles"] == 1
    assert result["input_w"] == pytest.approx(0.062)
    assert result["efficiency"] == pytest.approx(0.05 / 0.062)
    with pytest.raises(ValueError, match="no complete"):
        bench.load_window(t, w, bench.Case("skip"), (1, 6))


def test_saturated_interlock_counts_carrier_periods_with_ring_continuously_enabled():
    t = list(range(9))
    w = {"clk": [0, 2, 2, 0, 0, 2, 2, 0, 0], "en": [2] * 9, "vdd": [2] * 9}
    assert bench.complete_cycles(t, w, bench.Case("interlock", "interlock"), (0, 8)) == (
        0.5, 4.5, 1, "clock")


@pytest.mark.parametrize("method", ["skip", "amplitude", "interlock"])
def test_integrated_inventory_uses_the_requested_regulator_and_phase_logic(method):
    # A renamed include must not silently turn a comparison into a second copy
    # of the selected circuit when CI runs without ngspice or a PDK.
    devices = bench.soa.inventory(bench.circuit(bench.Case(method, method)))
    assert devices["xpass"].nets == ("vp", "drive", "vdd", "0")
    assert devices["xfb"].nets[1] == "fb"
    assert ("xheader" in devices) == (method != "amplitude")
    assert ("xphasea.xn" in devices) == (method != "interlock")
    assert ("xnora.xn2" in devices) == (method == "interlock")

"""Isolation topology, fault stimuli and discharge timing (issue #36)."""

import sys
from pathlib import Path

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

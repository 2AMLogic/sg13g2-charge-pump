"""``harness.soa``: inventory, limits table and scoring. No PDK, no ngspice.

Every (device type, check) row gets a planted fault just over its bound and a
control just under it. Published bounds are used as they are. Rows that are
``OPEN`` in the table get :data:`TEST_BOUND_V`, a number made up for the test
that is **not** a device limit.
"""

import dataclasses
import json

import pytest

from harness import soa

TEST_BOUND_V = 1.0  # NOT a device limit
TABLE = soa.load_limits()
ROWS = [(model, check) for model, (family, _) in soa.DEVICES.items() for check in soa.CHECKS[family]]


def card(model, length="1u"):
    """One instance with a distinct node on every terminal."""
    terminals = soa.DEVICES[model][1]
    return f"x1 {' '.join('n_' + t for t in terminals)} {model} w=1u l={length}\n"


def run(deck, waves=None, *, time=(0.0, 1e-9, 2e-9), temp_c=27.0, limits=None, substrate="0", corner="tt"):
    """Score ``deck`` with every node at 0 V except those given in ``waves``."""
    devices = soa.inventory(deck)
    voltages = {node: [0.0] * len(time) for node in soa.nodes(devices, substrate)}
    voltages.update(waves or {})
    return soa.score(devices, time, voltages, corner=corner, temp_c=temp_c,
                     stop_time_s=time[-1], limits=limits, substrate=substrate)


def result(report, check, device="x1"):
    (found,) = [r for r in report.results if (r.device, r.check) == (device, check)]
    return found


def test_bound(model, check):
    """``(limits, bound)`` with a numeric bound on this row."""
    bound = TABLE[model][check]
    if bound.volts is not None:
        return TABLE, bound
    bound = soa.Bound(TEST_BOUND_V, temp_c=27.0, source="TEST ONLY, not a device limit")
    return {**TABLE, model: {**TABLE[model], check: bound}}, bound


test_bound.__test__ = False


def plant(model, check, volts, **kwargs):
    """Put ``volts`` of V(a)-V(b) on the middle sample of one check's pair."""
    a, b, _ = soa.CHECKS[soa.DEVICES[model][0]][check]
    net = lambda terminal: "vsub" if terminal == soa.SUBSTRATE else "n_" + terminal
    waves = {net(a): [0.0, volts, 0.0]}
    return run(card(model), waves, substrate="vsub", **kwargs)


class TestPlantedFaults:
    @pytest.mark.parametrize("model, check", ROWS)
    def test_just_over_is_flagged_and_just_under_passes(self, model, check):
        limits, bound = test_bound(model, check)
        over = result(plant(model, check, bound.volts + 0.001, limits=limits, temp_c=bound.temp_c), check)
        assert over.status == soa.FAIL
        assert over.peak_v == pytest.approx(bound.volts + 0.001)
        assert over.time_s == 1e-9 and over.corner == "tt"
        under = result(plant(model, check, bound.volts - 0.001, limits=limits, temp_c=bound.temp_c), check)
        assert under.status == soa.PASS

    @pytest.mark.parametrize("model, check", [r for r in ROWS if soa.CHECKS[soa.DEVICES[r[0]][0]][r[1]][2]])
    def test_magnitude_checks_catch_the_negative_direction(self, model, check):
        limits, bound = test_bound(model, check)
        over = plant(model, check, -(bound.volts + 0.001), limits=limits, temp_c=bound.temp_c)
        assert result(over, check).status == soa.FAIL

    @pytest.mark.parametrize("model, low, high, check", [
        # NMOS: the p body is the anode.
        ("sg13_hv_nmos", "n_drain", "n_body", "bd"), ("sg13_hv_nmos", "n_source", "n_body", "bs"),
        # PMOS: the p+ diffusion is the anode, the n-well body the cathode.
        ("sg13_hv_pmos", "n_body", "n_drain", "bd"), ("sg13_hv_pmos", "n_body", "n_source", "bs"),
        ("sg13_hv_pmos", "n_body", "vsub", "well"),
        ("dpantenna", "n_cathode", "vsub", "well"),
        ("isolbox", "n_nwell", "n_isosub", "isosub_nwell"), ("isolbox", "n_nwell", "n_sub", "sub_nwell"),
    ])
    def test_junction_polarity(self, model, low, high, check):
        report = run(card(model), {high: [0.0, 0.7, 0.0], low: [0.0, 0.0, 0.0]}, substrate="vsub")
        assert result(report, f"{check}_forward").peak_v == 0.7
        reverse = result(run(card(model), {low: [2.0] * 3}, substrate="vsub"), f"{check}_reverse")
        assert reverse.peak_v == 2.0
        assert result(run(card(model), {low: [2.0] * 3}, substrate="vsub"), f"{check}_forward").peak_v == -2.0

    @pytest.mark.parametrize("model, minimum", [("sg13_hv_nmos", 0.6), ("sg13_hv_pmos", 0.5)])
    def test_gate_length_below_the_stated_minimum_is_flagged(self, model, minimum):
        at = run(card(model, f"{minimum}u"))
        assert result(at, "vgs").status == soa.PASS
        short = result(run(card(model, f"{minimum - 0.01:.2f}u")), "vgs")
        assert short.status == soa.FAIL and "gate length" in short.note
        assert run(card(model, f"{minimum - 0.01:.2f}u")).verdict == soa.FAIL

    def test_unreadable_gate_length_is_an_error(self):
        for deck in ("x1 d g s b sg13_hv_nmos w=1u\n", "x1 d g s b sg13_hv_nmos l={2*lmin}\n",
                     "x1 d g s b sg13_hv_nmos l='lg'\n",
                     ".param lg=1u\n.param lg=0.3u\nx1 d g s b sg13_hv_nmos l={lg}\n"):
            with pytest.raises(soa.SoaError, match="gate length"):
                run(deck)


class TestOpenAndTemperature:
    def test_open_reports_its_peak_and_is_never_a_pass(self):
        report = run(card("sg13_hv_nmos"), {"n_gate": [0.0, 0.0, 9.0], "n_source": [0.0, 0.0, 9.0]})
        vgd = result(report, "vgd")
        assert (vgd.status, vgd.bound_v, vgd.peak_v, vgd.time_s) == (soa.OPEN, "OPEN", 9.0, 2e-9)
        assert result(report, "vgs").status == soa.PASS
        assert report.verdict == soa.INCOMPLETE and report.ok is False
        assert "OPEN" in report.format() and report.as_dict()["ok"] is False

    @pytest.mark.parametrize("model, stated, other", [
        ("sg13_hv_nmos", 27.0, 125.0), ("sg13_hv_pmos", 27.0, -40.0), ("sg13_lv_nmos", 125.0, 27.0)])
    def test_off_temperature_is_marked_and_not_passed(self, model, stated, other):
        assert result(run(card(model), temp_c=stated), "vgs").status == soa.PASS
        report = run(card(model), temp_c=other)
        vgs = result(report, "vgs")
        assert vgs.status == soa.OFF_TEMPERATURE and vgs.bound_temp_c == stated
        assert f"run is at {other:g} C" in vgs.note and soa.OFF_TEMPERATURE in report.format()
        over = result(run(card(model), {"n_gate": [4.0] * 3}, temp_c=other), "vgs")
        assert over.status == soa.FAIL and "stated at" in over.note

    @pytest.mark.parametrize("model, polarity", [("sg13_hv_nmos", 1), ("sg13_hv_pmos", -1)])
    @pytest.mark.parametrize("temp_c, at_limit_status", [
        (-40.0, soa.OFF_TEMPERATURE), (27.0, soa.PASS), (125.0, soa.OFF_TEMPERATURE),
    ])
    def test_hv_gate_at_limit_and_at_high_supply(self, model, polarity, temp_c, at_limit_status):
        at_limit = plant(model, "vgs", polarity * 3.3, temp_c=temp_c)
        assert result(at_limit, "vgs").status == at_limit_status
        assert at_limit.verdict == soa.INCOMPLETE

        at_high_supply = plant(model, "vgs", polarity * 3.63, temp_c=temp_c)
        assert result(at_high_supply, "vgs").status == soa.FAIL
        assert at_high_supply.verdict == soa.FAIL

    def test_all_pass_is_the_only_ok(self):
        limits = {model: {check: test_bound(model, check)[1] for check in rows} for model, rows in TABLE.items()}
        assert run(card("cap_cmim"), limits=limits).ok
        assert run(card("cap_cmim")).verdict == soa.INCOMPLETE


class TestWholeTransient:
    @pytest.mark.parametrize("index", [0, 3])
    def test_peak_at_the_first_or_last_sample(self, index):
        time = (0.0, 1e-9, 5e-9, 1e-6)
        wave = [0.1] * 4
        wave[index] = 4.0
        vgs = result(run(card("sg13_hv_nmos"), {"n_gate": wave}, time=time), "vgs")
        assert (vgs.status, vgs.peak_v, vgs.time_s) == (soa.FAIL, 4.0, time[index])

    @pytest.mark.parametrize("time, stop, match", [
        ((1e-9, 2e-9), 2e-9, "startup"), ((0.0, 1e-9), 2e-9, "truncated"),
        ((0.0, 2e-9, 1e-9), 1e-9, "non-decreasing"), ((0.0,), 1e-9, "two"),
        ((0.0, float("nan")), 1e-9, "finite")])
    def test_partial_or_malformed_time_is_refused(self, time, stop, match):
        devices = soa.inventory("x1 a b cap_cmim\n")
        waves = {"a": [0.0] * len(time), "b": [0.0] * len(time)}
        with pytest.raises(soa.SoaError, match=match):
            soa.score(devices, time, waves, corner="tt", temp_c=27, stop_time_s=stop)

    @pytest.mark.parametrize("waves, match", [
        ({"a": [0, 0]}, "no waveform for node 'b'"), ({"a": [0, 0], "b": [0]}, "samples"),
        ({"a": [0, 0], "b": [0, float("inf")]}, "finite")])
    def test_missing_or_malformed_waveform_is_refused(self, waves, match):
        with pytest.raises(soa.SoaError, match=match):
            soa.score(soa.inventory("x1 a b cap_cmim\n"), (0, 1), waves, corner="tt", temp_c=27, stop_time_s=1)

    def test_empty_inventory_is_not_a_clean_result(self):
        with pytest.raises(soa.SoaError, match="empty inventory"):
            run("v1 a 0 1\nr1 a 0 1k\n")


class TestInventory:
    def test_hierarchy_globals_ground_and_length_parameters(self):
        deck = """* mixed case, continuation, params
.param lmain=0.45u
.GLOBAL vddg
.subckt cell d g l=0.7u
XM1 d g local GND sg13_hv_nmos w=1u l={l} ng=1 m=1
XM2 local g vddg vddg sg13_hv_pmos w=1u
+ l=lmain
.ends
xa out in cell
xb out2 in cell L = 0.3u
"""
        devices = soa.inventory(deck)
        assert devices["xa.xm1"].nets == ("out", "in", "xa.local", "0")
        assert devices["xa.xm2"].nets == ("xa.local", "in", "vddg", "vddg")
        assert devices["xa.xm1"].length_um == pytest.approx(0.7)
        assert devices["xb.xm1"].length_um == pytest.approx(0.3)
        assert devices["xb.xm2"].length_um == pytest.approx(0.45)
        assert soa.nodes(devices) == ("in", "out", "out2", "vddg", "xa.local", "xb.local")

    def test_a_length_the_caller_shadows_is_not_read_from_the_global(self):
        deck = (".param lg=1u\n.subckt leaf d\nx1 d d d d sg13_hv_nmos l={lg}\n.ends\n"
                ".subckt mid d lg=0.3u\nxl d leaf\n.ends\nxm n mid\n")
        assert soa.inventory(deck)["xm.xl.x1"].length_um is None

    def test_fragments_control_blocks_and_end(self):
        devices = soa.inventory(".control\nrun\n.endc\nx1 a b cap_cmim\n.end\nx9 a b cap_cmim\n", "x2 a b cap_cmim\n")
        assert set(devices) == {"x1", "x2"}

    @pytest.mark.parametrize("deck, match", [
        ("x1 c b e bn npn13g2\n", "unknown device type 'npn13g2'"),
        ("x1 a b cparasitic\n", "unknown device type"),
        (".subckt w a\nx1 a a mystery\n.ends\nx2 n w\n", "unknown device type 'mystery'"),
        ("m1 d g s b somemodel\n", "raw semiconductor"), ("d1 a c dmod\n", "raw semiconductor"),
        ("n1 d g s b psp\n", "raw semiconductor"),
        (".include other.spice\n", "hide devices"), (".lib models.lib mos_tt\n", "hide devices"),
        (".option scale=1e-6\n", "scale"),
        (".if (1)\nx1 a b cap_cmim\n.endif\n", "conditional"),
        ("x1 a b c sg13_hv_nmos\n", "takes 4 nets"),
        (".subckt cap_cmim a b\n.ends\n", "shadowing"),
        (".subckt c a\n.ends\nx1 p q c\n", "port-count"),
        ("x1 a b cap_cmim\nx1 c d cap_cmim\n", "duplicate instance"),
        (".subckt c a\nx1 a c\n.ends\nx1 p c\n", "recursive"),
        (".subckt c a\n", "unterminated"),
    ])
    def test_anything_that_cannot_be_rated_is_an_error(self, deck, match):
        with pytest.raises(soa.SoaError, match=match):
            soa.inventory(deck)


class TestLimitsTable:
    def test_only_gate_source_has_a_published_bound(self):
        numeric = {(m, c): (b.volts, b.temp_c, b.min_length_um)
                   for m, rows in TABLE.items() for c, b in rows.items() if b.volts is not None}
        assert numeric == {("sg13_hv_nmos", "vgs"): (3.3, 27.0, 0.6), ("sg13_hv_pmos", "vgs"): (3.3, 27.0, 0.5),
                           ("sg13_lv_nmos", "vgs"): (1.65, 125.0, None), ("sg13_lv_pmos", "vgs"): (1.65, 125.0, None)}

    def test_every_row_has_a_source_or_is_open_with_a_reason(self):
        for rows in TABLE.values():
            for bound in rows.values():
                assert bound.source if bound.volts is not None else bound.note

    @pytest.mark.parametrize("mutate, match", [
        (lambda d: d["rsil"]["checks"].pop("ends"), "with checks"),
        (lambda d: d.pop("rsil"), "device types"),
        (lambda d: d["rsil"]["checks"]["ends"].update(bound_v=None), "positive number or 'OPEN'"),
        (lambda d: d["sg13_hv_nmos"]["checks"]["vgs"].pop("source"), "needs a source"),
        (lambda d: d["sg13_hv_nmos"]["checks"]["vgs"].pop("temp_c"), "temp_c"),
    ])
    def test_a_damaged_table_is_refused(self, tmp_path, mutate, match):
        table = json.loads(soa.LIMITS_PATH.read_text(encoding="utf-8"))
        mutate(table["devices"])
        path = tmp_path / "limits.json"
        path.write_text(json.dumps(table), encoding="utf-8")
        with pytest.raises(soa.SoaError, match=match):
            soa.load_limits(path)

    def test_a_row_missing_from_supplied_limits_is_an_error(self):
        with pytest.raises(soa.SoaError, match="no row"):
            run(card("cap_cmim"), limits={})

    def test_report_carries_device_pair_peak_time_and_corner(self):
        report = run(card("cap_cmim"), {"n_plus": [0.0, 2.0, 2.0]}, corner="ss_hot")
        (only,) = report.results
        assert dataclasses.astuple(only)[:9] == (
            "x1", "cap_cmim", "plate", ("plus", "minus"), ("n_plus", "n_minus"), 2.0, 1e-9, "ss_hot", 27.0)
        assert "x1 (cap_cmim) plate [plus-minus: n_plus, n_minus] peak 2.000 V at 1e-09 s, corner ss_hot" \
            in report.format()

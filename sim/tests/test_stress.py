"""The live device-stress check (``harness.stress``): ``runner.run_point``
saves the transient waveforms the checker needs, scores them, and never
lets an unscored point through as ``ok``; the record carries the verdict.

No PDK and no ngspice: a stub ``subprocess.run`` stands in for the simulator.
It reads the deck ``run_point`` composed, writes the waveform file the deck's
``wrdata`` line names (from a closed-form gate pulse), and prints the
measurements. Real-model runs are the recorded evidence under ``sim/``.
"""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))

from harness import cli, report, runner, soa, stress  # noqa: E402
from harness.corners import build_grid, resolve_corners  # noqa: E402
from harness.pdk import find_pdk  # noqa: E402
from harness.testbench import load  # noqa: E402

MODELS = ("cornerMOShv.lib", "cornerMOSlv.lib", "cornerCAP.lib")
FRAGMENT = """\
* stress bench fragment: HV NMOS in a subcircuit, a MiM, a gate pulse.
Vg ng 0 pwl(0 0 10n 0 20n {vg_peak} 80n {vg_peak} 90n 0)
Vdd vdd 0 3.3
Rl vdd out 100k
XC out 0 cap_cmim w=10u l=10u
.subckt cell d g
XM1 d g s 0 sg13_hv_nmos w=2u l={lg}
Rs s 0 1k
.ends
xn out ng cell
"""


def manifest(**overrides) -> dict:
    tb = {
        "name": "stress", "netlist": "frag.spice",
        "description": "stub stress bench", "claim": "stub claim",
        "nominal_supply_v": 3.3, "supply_tolerance": 0.0, "temperatures_c": [27],
        "analyses": ["tran 1n 100n"],
        "measure": {"v_gate": "vecmax(v(ng))"},
        "checks": {"v_gate": {"max": 3.3}},
        "params": {"lg": "1u", "vg_peak": "3.0"},
    }
    tb.update(overrides)
    return tb


def rows(times, *vectors):
    """``wrdata``'s ``(scale, value)`` pairs for ``time`` and each vector."""
    return "\n".join(
        "  ".join(f"{v:.10e}" for v in [t, t] + [x for vec in vectors for x in (t, vec[i])])
        for i, t in enumerate(times)) + "\n"


def pulse_wave(peak, vectors, stop_n=100):
    """``wrdata`` output for the fragment's gate pulse: the gate and the
    transistor's gate (through ``Rg``) follow ``Vg``, every other node is 0.
    The solver's "timesteps" are 1 ns here."""
    times = [n * 1e-9 for n in range(stop_n + 1)]

    def pwl(t):
        if t < 10e-9:
            return 0.0
        if t < 20e-9:
            return peak * (t - 10e-9) / 10e-9
        if t <= 80e-9:
            return peak
        if t < 90e-9:
            return peak * (90e-9 - t) / 10e-9
        return 0.0

    gate = [pwl(t) for t in times]
    series = {"v(ng)": gate}
    return rows(times, *[series.get(v, [0.0] * len(times)) for v in vectors.split()[1:]])


def ngspice_stub(wave=None, *, exit_code=0, stderr=""):
    """A ``subprocess.run`` stand-in for ``ngspice -b``."""
    def run(argv, capture_output, text, timeout, cwd, check):
        deck = Path(argv[2]).read_text()
        peak = float(re.search(r"^\.param vg_peak=(\S+)$", deck, re.M)[1])
        out = "".join(f"m_{name} = {peak:.10e}\n" for name in re.findall(r"^  let m_(\w+) =", deck, re.M))
        export = re.search(r"^  wrdata (\S+) (.*)$", deck, re.M)
        if export and wave is not None:
            (Path(cwd) / export[1]).write_text(wave(peak, export[2]))
        return subprocess.CompletedProcess(argv, exit_code, out, stderr)
    return run


class Bench:
    """A stub PDK and one testbench, loaded the way the CLI loads one."""

    def __init__(self, tmp_path: Path, tb_json: dict | None = None, fragment: str = FRAGMENT):
        root = tmp_path / "ihp-sg13g2"
        models = root / "libs.tech/ngspice/models"
        models.mkdir(parents=True)
        for name in MODELS:
            (models / name).touch()
        (root / ".fetched-version").write_text("0.3.0\n")
        env = mock.patch.dict(os.environ, {"SG13G2_PDK_PATH": str(root)})
        env.start()
        self._env = env
        os.environ.pop("PDK", None)
        for rel in ("psp103.osdi", "psp103_nqs.osdi", "r3_cmc.osdi", "mosvar.osdi"):
            path = root / "libs.tech/ngspice/osdi" / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"stub")
        self.exp = tmp_path / "stress"
        (self.exp / "testbench").mkdir(parents=True)
        (self.exp / "testbench" / "tb.json").write_text(json.dumps(tb_json or manifest()))
        (self.exp / "testbench" / "frag.spice").write_text(fragment)
        self.tb = load(self.exp)
        self.pdk = find_pdk(SIM)
        self.point = build_grid(resolve_corners(["tt"]), (27.0,), [3.3])[0]
        self.workdir = tmp_path / "work"

    def close(self):
        self._env.stop()

    def run(self, wave=None, **stub_kw):
        with mock.patch.object(runner.subprocess, "run", ngspice_stub(wave, **stub_kw)):
            return runner.run_point(self.tb, self.pdk, self.point, self.workdir)

    def plan(self):
        circuit = runner.compose_circuit(self.tb, self.pdk, self.point, inventory=True)
        return stress.Stress.plan(self.tb, self.point, self.workdir / "w", "\n".join(circuit)), circuit


@pytest.fixture
def bench(tmp_path):
    b = Bench(tmp_path)
    yield b
    b.close()


def vgs(soa_report):
    """The ``xn.xm1`` gate-source result of a point's stress report."""
    (found,) = [r for r in soa_report["results"] if (r["device"], r["check"]) == ("xn.xm1", "vgs")]
    return found


class TestPlan:
    def test_every_node_is_saved_including_hierarchical_ones(self, bench):
        plan, _ = bench.plan()
        assert plan.nodes == ("ng", "out", "xn.s")
        assert plan.stop_time_s == pytest.approx(100e-9) and plan.problem is None and plan.applicable
        assert plan.export_lines == ["setplot tran1", "wrdata w time v(ng) v(out) v(xn.s)"]

    def test_inventory_is_built_from_the_deck_text_not_only_the_fragment(self, bench):
        plan, circuit = bench.plan()
        # l={lg} has its value only in the harness's own .param line.
        assert plan.devices["xn.xm1"].length_um == pytest.approx(1.0)
        text = "\n".join(circuit)
        assert ".param lg=1u" in text and ".param vdd_val=3.3" in text and FRAGMENT in text
        assert ".lib " not in text and ".include " not in text

    def test_the_deck_carries_the_export_after_the_measurements(self, bench):
        bench.run(pulse_wave)
        deck = (bench.workdir / "tt_27c_3.30v.spice").read_text()
        control = deck[deck.index(".control"):].splitlines()
        assert control[-4:] == ["  setplot tran1", "  wrdata tt_27c_3.30v.wave time v(ng) v(out) v(xn.s)",
                                ".endc", ".end"]
        assert control.index("  print m_v_gate") < control.index("  setplot tran1")

    def test_no_tran_analysis(self, bench):
        bench.tb.analyses = ("op",)
        plan, _ = bench.plan()
        assert not plan.applicable and plan.export_lines == []
        assert plan.score() == {"verdict": stress.UNSCORED, "category": "no_transient",
                                "reason": "no tran analysis in this testbench: no transient was checked"}

    def test_two_tran_statements_cannot_be_scored(self, bench):
        bench.tb.analyses = ("tran 1n 100n", "tran 1n 200n")
        plan, _ = bench.plan()
        assert "2 tran analyses" in plan.problem and plan.export_lines == []


class TestRunPoint:
    def test_in_bounds_is_scored_and_incomplete_not_pass(self, bench):
        result = bench.run(pulse_wave)
        assert result.status == "ok" and result.measurements == {"v_gate": 3.0}
        assert (result.wave, result.wave_path) == ("tt_27c_3.30v.wave", bench.workdir / "tt_27c_3.30v.wave")
        soa_report = result.soa
        assert (soa_report["verdict"], soa_report["corner"], soa_report["temp_c"]) == ("INCOMPLETE", "tt", 27.0)
        assert soa_report["stop_time_s"] == pytest.approx(100e-9)
        assert (soa_report["samples"], soa_report["devices"]) == (101, 2)
        assert vgs(soa_report)["status"] == soa.PASS
        assert not any(r["status"] == soa.FAIL for r in soa_report["results"])
        # scratch is outside the experiment: a bare name, never a host path
        assert result.as_dict(base=bench.exp)["wave"] == "tt_27c_3.30v.wave"

    def test_planted_over_bound_gate_is_fail_with_device_pair_peak_and_time(self, bench):
        bench.tb.params["vg_peak"] = "3.6"
        result = bench.run(pulse_wave)
        assert result.status == "ok" and result.soa["verdict"] == soa.FAIL
        found = vgs(result.soa)
        assert (found["device"], found["model"], found["check"]) == ("xn.xm1", "sg13_hv_nmos", "vgs")
        assert (found["terminals"], found["nets"]) == (("gate", "source"), ("ng", "xn.s"))
        assert (found["peak_v"], found["time_s"], found["status"]) == (pytest.approx(3.6), 20e-9, soa.FAIL)

    def test_waveforms_go_to_the_log_dir_and_the_deck_is_retained(self, bench):
        bundle = bench.exp / "corners" / "x"
        with mock.patch.object(runner.subprocess, "run", ngspice_stub(pulse_wave)):
            result = runner.run_point(bench.tb, bench.pdk, bench.point, bench.workdir, log_dir=bundle)
        assert result.wave_path == bundle / "tt_27c_3.30v.wave" and result.wave_path.is_file()
        assert result.as_dict(base=bench.exp)["wave"] == os.path.relpath(result.wave_path, bench.exp)

    @pytest.mark.parametrize("wave, match", [
        (None, "cannot read waveform"),
        (lambda peak, vectors: pulse_wave(peak, vectors, stop_n=80), "truncated run"),
        (lambda peak, vectors: "not numbers\n", "not a row of numbers"),
        (lambda peak, vectors: rows([1e-9, 2e-9], [0, 0], [0, 0], [0, 0]), "startup is not covered"),
    ])
    def test_a_point_that_cannot_be_scored_is_visibly_unscored_and_not_ok(self, bench, wave, match):
        result = bench.run(wave)
        assert result.status == "failed"
        assert result.message.startswith("SOA unscored:") and match in result.message
        assert result.soa["verdict"] == stress.UNSCORED and match in result.soa["reason"]
        assert result.measurements == {"v_gate": 3.0} and result.missing == []
        assert result.as_dict()["soa"]["verdict"] == stress.UNSCORED

    def test_a_stale_waveform_is_never_scored(self, bench):
        bench.workdir.mkdir()
        (bench.workdir / "tt_27c_3.30v.wave").write_text(pulse_wave(3.0, "time v(ng) v(out) v(xn.s)"))
        result = bench.run(None)
        assert result.status == "failed" and "cannot read waveform" in result.message

    def test_a_deck_the_checker_refuses_is_unscored(self, tmp_path):
        b = Bench(tmp_path, fragment=FRAGMENT + "Q1 c b e bn npn13g2\n")
        try:
            result = b.run(pulse_wave)
        finally:
            b.close()
        assert result.status == "failed"
        assert "the checker refused the deck: raw semiconductor card 'q1'" in result.message
        assert not (b.workdir / "tt_27c_3.30v.wave").exists()

    def test_no_tran_analysis_keeps_the_point_ok_and_says_so(self, bench):
        bench.tb.analyses = ("op",)
        result = bench.run(None)
        assert result.status == "ok" and result.wave == ""
        assert result.soa["verdict"] == stress.UNSCORED and "no tran analysis" in result.soa["reason"]

    def test_a_failed_simulation_is_unscored(self, bench):
        result = bench.run(pulse_wave, exit_code=1)
        assert result.status == "failed" and result.soa["verdict"] == stress.UNSCORED
        assert result.soa["reason"] == "simulation did not complete: ngspice exit 1"

    def test_a_timeout_is_unscored(self, bench):
        def hang(argv, **kw):
            raise subprocess.TimeoutExpired(argv, 1, output=b"", stderr=b"")
        with mock.patch.object(runner.subprocess, "run", hang):
            result = runner.run_point(bench.tb, bench.pdk, bench.point, bench.workdir)
        assert result.status == "error" and result.soa["reason"].startswith("simulation did not complete")


def record_for(bench, results, **kw):
    points = [r.point for r in results]
    return report.build_record(
        bench.tb, bench.pdk, points, results, "ngspice-46", SIM.parent, "20261229-000000-abcdef0",
        "2026-12-29T00:00:00+00:00", 1.0, evidence_dir=bench.exp / "corners" / "x", **kw)


class TestReviewRegressions:
    @pytest.mark.parametrize("overrides, fragment", [
        ({"analyses": ["run"]}, FRAGMENT + ".tran 1n 100n\n"),
        ({"analyses": ["run"]}, FRAGMENT),
        ({"analyses": ["op"]}, FRAGMENT + ".TRAN 1n 100n\n"),
        ({"analyses": ["tran 1n 100n", "run"]}, FRAGMENT),
        ({"options": ["interp"]}, FRAGMENT),
        ({}, FRAGMENT + ".option reltol=1e-3\n+ INTERP\n"),
        ({"analyses": ["set interp", "tran 1n 100n"]}, FRAGMENT),
    ])
    def test_an_unidentifiable_or_interpolated_transient_fails(self, tmp_path, overrides, fragment):
        b = Bench(tmp_path, manifest(**overrides), fragment)
        try:
            result = b.run(pulse_wave)
        finally:
            b.close()
        assert result.status == "failed" and result.soa["category"] == "ambiguous_transient"

    def test_hook_and_fragment_are_captured_once(self, bench):
        values = iter(["1u", "0.3u"])
        original = bench.tb.netlist.read_text()
        bench.tb.netlist.write_text(original.replace("l={lg}", "l=0.3u"))
        with mock.patch.object(runner.subprocess, "run", ngspice_stub(pulse_wave)):
            runner.run_point(bench.tb, bench.pdk, bench.point, bench.workdir,
                             extra_subckts=lambda pdk: [f".param hook={next(values)}"])
        deck = (bench.workdir / "tt_27c_3.30v.spice").read_text()
        assert ".param hook=1u" in deck
        included = Path(re.findall(r'^\.include "(.*)"$', deck, re.M)[-1])
        assert included.read_text() == original

    def test_a_directory_with_a_space(self, bench):
        bench.workdir = bench.workdir.parent / "work dir"
        bundle = bench.workdir.parent / "log dir"
        with mock.patch.object(runner.subprocess, "run", ngspice_stub(pulse_wave)):
            result = runner.run_point(bench.tb, bench.pdk, bench.point, bench.workdir, log_dir=bundle)
        assert result.status == "ok" and result.wave_path == bundle / "tt_27c_3.30v.wave"
        assert result.wave_path.is_file()

    def test_local_only_record_keeps_diagnostics_out(self, bench):
        result = bench.run(pulse_wave, exit_code=1, stderr="Error: SECRET-MODEL-LINE")
        assert "SECRET" in result.soa["reason"]
        record = record_for(bench, [result], raw_evidence="local")
        assert "SECRET" not in json.dumps(record) + report.render_markdown(record)
        assert "simulation did not complete; detail in the local log" in record["points"][0]["soa"]["reason"]


class TestRecord:
    def scored(self, bench, verdict="INCOMPLETE", **result_kw):
        base = bench.run(pulse_wave)
        return runner.PointResult(point=base.point, status="ok", measurements=base.measurements,
                                  soa={"verdict": verdict, "corner": "tt", "temp_c": 27.0, "stop_time_s": 100e-9,
                                       "samples": 101, "devices": 2, "results": base.soa["results"]}, **result_kw)

    def test_incomplete_is_the_status_and_is_rendered_as_no_pass(self, bench):
        result = bench.run(pulse_wave)
        record = record_for(bench, [result])
        text = report.render_markdown(record)
        assert record["status"] == "incomplete" and record["soa"] == {"verdict": "INCOMPLETE"}
        assert "**INCOMPLETE**" in text and "No pass is claimed" in text and "**PASS**" not in text
        assert "**INCOMPLETE** — every terminal pair" in text
        assert "SOA: INCOMPLETE at corner tt, 27 C" in text
        assert "  PASS            xn.xm1 (sg13_hv_nmos) vgs [gate-source: ng, xn.s] peak 3.000 V at 2e-08 s" in text
        # the scratch waveform lies outside the experiment: named, never as a host path
        assert "wave `tt_27c_3.30v.wave`" in text and str(bench.workdir) not in text

    def test_fail_is_the_status_and_names_the_check(self, bench):
        bench.tb.params["vg_peak"] = "3.6"
        record = record_for(bench, [bench.run(pulse_wave)])
        text = report.render_markdown(record)
        assert record["status"] == "fail"
        assert "- device stress (SOA): 1 check(s) over a bound" in text
        assert "  FAIL            xn.xm1 (sg13_hv_nmos) vgs [gate-source: ng, xn.s] peak 3.600 V at 2e-08 s" in text
        assert "bound 3.3 V @ 27 C" in text

    def test_unscored_point_is_an_error_record_that_says_why(self, bench):
        record = record_for(bench, [bench.run(None)])
        text = report.render_markdown(record)
        assert record["status"] == "error" and record["soa"] == {"verdict": "UNSCORED"}
        assert "**UNSCORED** -- cannot read waveform" in text and "**FAIL**" not in text

    def test_no_transient_does_not_block_a_pass_but_is_stated(self, bench):
        bench.tb.analyses = ("op",)
        record = record_for(bench, [bench.run(None)])
        text = report.render_markdown(record)
        assert record["status"] == "pass" and record["soa"] == {"verdict": "UNSCORED"}
        assert "**UNSCORED** -- no tran analysis in this testbench: no transient was checked" in text

    def test_only_a_pass_verdict_passes_and_characterization_does_not_hide_it(self, bench):
        assert record_for(bench, [self.scored(bench, "PASS")])["status"] == "pass"
        characterized = dict(record_kind="characterization", data_provenance="simulated")
        assert record_for(bench, [self.scored(bench, "INCOMPLETE")], extensions=report.BaseExtensions(**characterized))["status"] == "incomplete"

    def test_verdict_of_a_run_is_its_worst_point(self):
        assert stress.overall(["PASS", "INCOMPLETE", "FAIL"]) == "FAIL"
        assert stress.overall(["PASS", "PASS"]) == "PASS"
        assert stress.overall(["PASS", "INCOMPLETE"]) == "INCOMPLETE"
        assert stress.overall(["UNSCORED", "PASS"]) == "UNSCORED"
        assert stress.overall([]) == "UNSCORED"

    def test_record_round_trips_through_from_dict(self, bench):
        report_ = soa.Report.from_dict(bench.run(pulse_wave).soa)
        assert report_.verdict == soa.INCOMPLETE and report_.format().startswith("SOA: INCOMPLETE")


class TestCli:
    def run_cli(self, bench, results):
        err = io.StringIO()
        with mock.patch.object(cli, "ngspice_version", return_value="ngspice-46"), \
                mock.patch.object(cli, "run_grid", return_value=results), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(["run", str(bench.exp), "--corners", "tt", "--no-write", "--workdir", str(bench.exp / "ws")])
        return rc, err.getvalue()

    @pytest.mark.parametrize("verdict, rc", [("PASS", 0), ("INCOMPLETE", 1), ("FAIL", 1)])
    def test_no_write_exit_code_follows_the_stress_verdict(self, bench, verdict, rc):
        base = bench.run(pulse_wave)
        result = runner.PointResult(point=base.point, status="ok", measurements=base.measurements,
                                    soa={"verdict": verdict, "results": base.soa["results"]})
        assert self.run_cli(bench, [result])[0] == rc

    def test_fail_checks_are_printed_and_unscored_points_named(self, bench):
        bench.tb.params["vg_peak"] = "3.6"
        planted = bench.run(pulse_wave)
        rc, err = self.run_cli(bench, [planted])
        assert rc == 1 and "FAIL: SOA tt_27c_3.30v: FAIL            xn.xm1 (sg13_hv_nmos) vgs" in err
        rc, err = self.run_cli(bench, [bench.run(None)])
        assert rc == 1 and "UNSCORED: SOA tt_27c_3.30v: cannot read waveform" in err

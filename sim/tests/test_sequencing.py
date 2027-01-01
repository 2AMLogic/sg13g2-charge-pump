"""The sequencing experiment, from deck generation through an illustrative trace."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "topology"))

import sequencing as seq
from harness import soa


def test_inputs_distinguish_ground_open_and_each_held_phase():
    cards = {case: "\n".join(seq.sources(case, 3.3)) for case in seq.EVENT_S}
    assert "3.005u 3.3 3.015u 0)" in cards["vin_grounded"]
    assert "Sfeed supply vin" in cards["vin_disconnected"]
    assert "Vvin vin " not in cards["vin_disconnected"]
    assert "v(hold)*1" in cards["clk_held_high"] and "3.005u 0" in cards["clk_held_high"]
    assert "v(hold)*0" in cards["clkb_held_high"] and "3.015u 0" in cards["clkb_held_high"]
    assert "2n 3.3" in cards["fast_ramp"]
    assert "3.055u 0 3.255u 3.3" in cards["restart"]
    for case, text in cards.items():
        assert ("Sdis out vin" in text) == (case in {"control", "fast_ramp"})


def test_excursions_use_signed_linear_crossings_and_keep_status():
    # |VGS| falls through both thresholds, then rises again. Forward bias
    # has a different polarity and exactly equal endpoints do not add time.
    devices = soa.inventory("Xn d g s 0 sg13_hv_nmos l=0.6u")
    stop = seq.base.STOP_S
    t = [0, stop / 4, stop / 2, stop]
    v = {"g": [4, -4, 0, 4], "s": [0] * 4, "d": [-0.3, -0.3, -0.5, 0]}
    report = seq.score_window(devices, t, v, ("ss", 125, 2.97))
    rows = {r["check"]: r for r in report["results"]}
    assert report["verdict"] == rows["vgs"]["status"] == soa.FAIL
    assert rows["vgs"]["above_s"] / stop == pytest.approx(0.175)
    assert rows["vgs"]["above_at_end"] is True
    assert rows["bd_forward"]["status"] == soa.OPEN
    assert rows["bd_forward"]["peak_v"] == pytest.approx(0.5)
    assert rows["bd_forward"]["above_s"] / stop == pytest.approx(0.25 + 0.5 * 0.4)
    assert rows["bd_forward"]["above_at_end"] is False
    assert "threshold_v" not in rows["bd_reverse"]
    v["g"] = [0] * 4
    within = seq.score_window(devices, t, v, ("ss", 125, 2.97))
    assert next(r for r in within["results"] if r["check"] == "vgs")["status"] == soa.OFF_TEMPERATURE
    assert within["verdict"] == soa.INCOMPLETE


def test_event_window_interpolates_without_including_earlier_peak():
    time, volts = seq.event_window([0, 1, 2, 3], {"out": [6, 4, 0, 1]}, 1.5)
    assert time == [1.5, 2, 3]
    assert volts["out"] == [2, 0, 1]


@pytest.fixture
def built(tmp_path, monkeypatch):
    pdk = tmp_path / "ihp-sg13g2"
    models = pdk / "libs.tech/ngspice/models"
    models.mkdir(parents=True)
    for name in ("cornerMOShv.lib", "cornerMOSlv.lib", "cornerCAP.lib"):
        (models / name).touch()
    (pdk / ".fetched-version").write_text("0.3.0")
    monkeypatch.setenv("SG13G2_PDK_PATH", str(pdk))
    work = tmp_path / "test-run"
    seq.build(work)
    return work


def test_five_byte_identical_controls_and_one_fine_repeat_per_corner(built):
    request = json.loads((built / "request.json").read_text())
    assert request["backend"] == "batch"
    units = {u["id"] for u in request["decks"]}
    assert len(units) == 45
    refs = {p["id"]: p["deck_sha256"] for p in json.loads(seq.BASELINE.read_text())["points"]}
    for case in seq.EVENT_S:
        for corner in seq.base.CORNERS:
            name = seq.point_id(case, corner, False)
            assert name in units
            deck = built / f"{name}.cir"
            if case == "control":
                assert seq.base.sha(deck) == refs[seq.base.point_id("doubler", 3.0, corner)]
            if case == "fast_ramp":
                fine = built / f"{seq.point_id(case, corner, True)}.cir"
                assert fine.read_text() == deck.read_text().replace(seq.base.TRAN, seq.FINE_TRAN)


def test_builds_plan_each_candidate_once(built, tmp_path, monkeypatch):
    calls = []
    plan = seq.base.plan
    monkeypatch.setattr(seq.base, "plan", lambda c: calls.append(c) or plan(c))
    seq.build(tmp_path / "sequencing")
    assert calls == [seq.CANDIDATE]
    calls.clear()
    seq.base.build(tmp_path / "topology")
    assert calls == list(seq.base.CANDIDATES)


def test_control_compares_every_pair_by_window_and_status():
    reference = json.loads(seq.BASELINE.read_text())["points"][0]
    actual = json.loads(json.dumps(reference))
    rows = actual["windows"]["shutdown"]["results"]
    rows.reverse()
    assert seq.compare_control(actual, reference)["matches"]
    rows[0]["peak_v"] += 0.002
    assert not seq.compare_control(actual, reference)["matches"]
    rows[0]["peak_v"] -= 0.002
    rows[0]["status"] = soa.FAIL
    assert not seq.compare_control(actual, reference)["matches"]
    rows.pop()
    with pytest.raises(seq.waveform.WaveformError, match="coverage"):
        seq.compare_control(actual, reference)


def worker_pdk(release):
    return {"variant": "ihp-sg13g2", "stamp_scheme": "store-version-sha256", "stamp_text": f"store:{release}",
            "models_staged": False, "install": {"version": release}}


def synthetic_unit(built, name, times, engine_version="47"):
    """Outputs of one batch unit holding these sample times; never recorded."""
    unit_dir = built / "out" / name
    unit_dir.mkdir(parents=True)
    wave = unit_dir / "wave.dat"
    _, nodes = seq.base.plan("doubler")
    with wave.open("w") as handle:
        for t in times:
            v = {"out": 5, "a": 6, "b": 0}
            print(*(number for value in [t, *(v.get(n, 0) for n in nodes)] for number in (t, value)), file=handle)
    deck_sha = seq.base.sha(built / f"{name}.cir")
    inputs = {f: seq.base.sha(built / f) for f in ("doubler.spice", "plate_parasitics.spice")}
    unit = {"id": name, "status": "pass", "deck_sha256": deck_sha}
    key = {"deck_sha256": deck_sha, "inputs": inputs}
    if engine_version is not None:
        unit["engine_version"] = key["engine_version"] = engine_version
    (unit_dir / "unit.json").write_text(json.dumps({"key": key, "result": unit,
                                                    "output_sha256": {"wave.dat": seq.base.sha(wave)}}))
    return unit


def write_report(built, units, release="0.3.0", pdk=None):
    worker = {"pdk_stamp_comparison": {"status": "match"}}
    if release:
        worker["pdk"] = pdk or worker_pdk(release)
    remote = {"job_id": "synthetic", "worker_environment": worker}
    first_version = next((u["engine_version"] for u in units if u.get("engine_version")), None)
    environment = {"remote": remote, "engine": "ngspice", "engine_version": first_version}
    (built / "out/report.json").write_text(json.dumps({"environment": environment, "units": units}))


def every_step(max_step=0.25e-9):
    n = round(seq.base.STOP_S / max_step)
    return [float(f"{seq.base.STOP_S * i / n:.6e}") for i in range(n + 1)]


def test_partial_batch_report_scores_verified_wave_and_lists_every_missing_unit(built):
    corner = seq.base.CORNERS[0]
    name = seq.point_id("restart", corner, False)
    gapped = seq.point_id("vin_grounded", corner, False)
    control = seq.point_id("control", corner, False)
    coarse_fine = seq.point_id("fast_ramp", corner, True)
    write_report(built, [
        synthetic_unit(built, name, every_step()),
        synthetic_unit(built, gapped, (0, seq.base.STOP_S)),
        # One sample in a drift-averaging window used to divide by zero.
        synthetic_unit(built, control, (0, 1.5e-6, 2.2e-6, 3e-6, seq.base.STOP_S)),
        # Dense enough for a coarse deck, not for the fine one.
        synthetic_unit(built, coarse_fine, every_step()),
    ])
    result = seq.collect(built)
    points = result["points"]
    assert sum("unscored" in p for p in points) == 44
    reasons = {p["id"]: p.get("unscored", "") for p in points}
    for bad in (gapped, control, coarse_fine):
        assert reasons[bad].startswith("sample gap of"), reasons[bad]
    assert result["environment"]["worker_pdk"] == worker_pdk("0.3.0")
    p = next(p for p in points if p["id"] == name)
    assert p["whole"]["verdict"] == p["event"]["verdict"] == soa.FAIL
    assert p["vout_at_event"] == 5
    done = json.loads((built / "out" / name / "unit.json").read_text())
    assert p["wave_sha256"] == done["output_sha256"]["wave.dat"]
    assert len(p["whole"]["results"]) == 38
    text = seq.render({**result, "record_id": "synthetic"})
    assert "≥" in text and "UNSCORED" in text and "xmp1 / bd_forward" in text


def test_mixed_batch_checks_ngspice_version_per_unit(built):
    versions = [
        ("47", "47", None),
        ("45", "45", "ngspice 45 is below the minimum major version 46"),
        (None, None, "no reported ngspice version"),
        ("47", "45", "disagrees with completion record"),
        ("47", None, "completion record has no ngspice version"),
        ("unknown", "unknown", "unrecognized batch unit ngspice version"),
        ("46.0", "46.0", None),
    ]
    expected, units = {}, []
    fault_points = (p for p in seq.points() if p[0] in {"vin_grounded", "restart"})
    for (case, corner, fine), (reported, recorded, reason) in zip(fault_points, versions):
        name = seq.point_id(case, corner, fine)
        unit = synthetic_unit(built, name, every_step(), recorded)
        if reported is None:
            unit.pop("engine_version", None)
        else:
            unit["engine_version"] = reported
        units.append(unit)
        expected[name] = (reported, reason)
    write_report(built, units)

    result = seq.collect(built)
    assert result["environment"]["engine_version"] == "47"
    points = {p["id"]: p for p in result["points"]}
    assert {name for name in expected if "whole" in points[name]} == {
        name for name, (_, reason) in expected.items() if reason is None
    }
    for name, (version, reason) in expected.items():
        point = points[name]
        if reason:
            assert reason in point["unscored"]
        else:
            assert "unscored" not in point
            assert point["engine_version"] == version


@pytest.mark.parametrize("release", ["0.2.0", None])
def test_worker_release_is_checked_when_client_roots_disagree(built, tmp_path, monkeypatch, release):
    # KLT stamps the PDK_ROOT install while the harness picks SG13G2_PDK_PATH,
    # so "match" can describe a worker and a submit root that are both stale.
    monkeypatch.setenv("PDK_ROOT", str(tmp_path / "other-root"))
    name = seq.point_id("restart", seq.base.CORNERS[0], False)
    write_report(built, [synthetic_unit(built, name, every_step())], release)
    result = seq.collect(built)
    assert result["environment"]["client_pdk_version"] == "0.3.0"
    assert result["environment"]["pdk_stamp_comparison"] == {"status": "match"}
    assert all("worker PDK" in p["unscored"] for p in result["points"])
    assert result["environment"]["worker_pdk"] == (worker_pdk(release) if release else None)


@pytest.mark.parametrize(("stamp", "bundle", "reason"), [
    ("0.3.0", None, None),
    ("0.3.0\nfetched by hand", "0.3.0", None),
    ("0.2.0", "0.3.0", "release is 0.2.0, 0.3.0"),
    ("0.3.0", "0.2.0", "release is 0.2.0, 0.3.0"),
    ("0.2.0", None, "release is 0.2.0, the pin"),
])
def test_sources_stamp_is_read_by_the_project_revision_rule(built, stamp, bundle, reason):
    pdk = {"variant": "ihp-sg13g2", "stamp_scheme": "sources-sha256", "stamp_text": stamp,
           "models_staged": False, "install": {"version": bundle} if bundle else None}
    name = seq.point_id("restart", seq.base.CORNERS[0], False)
    write_report(built, [synthetic_unit(built, name, every_step())], pdk=pdk)
    point = next(p for p in seq.collect(built)["points"] if p["id"] == name)
    if reason:
        assert reason in point["unscored"]
    else:
        assert "unscored" not in point


def test_stamp_of_an_unknown_scheme_is_not_ignored():
    pdk = {**worker_pdk("0.3.0"), "stamp_scheme": "other"}
    assert "unreadable" in seq.worker_pdk_problem(pdk, "ihp-sg13g2")


def test_worst_fast_ramp_is_compared_at_the_same_corner_and_pair():
    points = []
    for index, corner in enumerate(seq.base.CORNERS):
        for fine in (False, True):
            # Opposite ranking for gate and junction. A change on the fine
            # grid must not cause the comparator to switch to a different pair.
            rows = [{"device": "xmn1", "check": "vgs", "threshold": "bound", "threshold_v": 3.3,
                     "peak_v": 3.0 + index * 0.1, "above_s": 0.0, "above_at_end": False},
                    {"device": "xmp2", "check": "bd_forward", "threshold": "screen", "threshold_v": 0.3,
                     "peak_v": 0.7 - index * 0.1, "above_s": 1e-9, "above_at_end": False}]
            if fine:
                rows[0]["peak_v"] += 0.001
                rows[1]["above_s"] += 0.5e-9
            points.append({"id": f"corner{index}", "case": "fast_ramp", "corner": corner, "fine": fine,
                           "whole": {"results": rows}})
    table = seq.sensitivity(points)
    assert "| bound | corner4 | xmn1 / vgs | 3.4 → 3.401 | 0 → 0 | +1 |" in table[2]
    assert "| screen | corner0 | xmp2 / bd_forward | 0.7 → 0.7 | 1 → 1.5 | +0 | +0.5 |" in table[3]

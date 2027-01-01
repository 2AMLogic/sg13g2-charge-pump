"""Batch stress study of the 3.0 V cross-coupled doubler (issue #19)."""

import bisect
import datetime as dt
import json
import re
import shutil
import sys
from itertools import pairwise
from pathlib import Path

import topology_compare as base
from harness import soa, waveform
from harness.pdk import revision_line

CANDIDATE = "doubler"
CLOCK_V = 3.0
BASELINE = base.SIM / "topology/records/20261229-074037-945ae83.json"
# Start of the event under study, seconds. For restart the preceding outage
# is still covered by the whole-run SOA check.
EVENT_S = {
    "control": 3e-6,
    "vin_grounded": 3.005e-6,
    "vin_disconnected": 3.005e-6,
    "clk_held_high": 3.005e-6,
    "clkb_held_high": 3.015e-6,
    "fast_ramp": 0.0,
    "no_discharge": 3e-6,
    "restart": 3.055e-6,
}
FINE_TRAN = "tran 0.5n 4.6u 0 0.05n"
FORWARD_SCREEN_V = 0.3   # DR-0002 proposal, separate from the published bounds
CONTROL_TOL_V = 0.001    # 1 mV absolute, including baseline peak rounding (0.1 mV)
MAX_STEP_S = 0.25e-9     # maximum step of base.TRAN
FINE_MAX_STEP_S = 0.05e-9
GAP_TOL_S = 2e-12        # seven exported digits resolve times near 4.6 us to 1 ps


def points():
    for case in EVENT_S:
        for corner in base.CORNERS:
            yield case, corner, False
            if case == "fast_ramp":
                yield case, corner, True


def point_id(case, corner, fine):
    prefix = case + ("_fine" if fine else "")
    return f"{prefix}_{base.point_id(CANDIDATE, CLOCK_V, corner)}"


def sources(case, vdd):
    # Keep component order as well as values identical for the control.
    cards = {card.split()[0]: card for card in base.stimulus(vdd, CLOCK_V, CANDIDATE)}
    if case == "control":
        return list(cards.values())
    if case == "fast_ramp":
        cards["Vvin"] = f"Vvin vin 0 pwl(0 0 2n {vdd} 4.0u {vdd} 4.4u 0)"
        return list(cards.values())

    for name in ("Vdis", "Sdis", ".model"):
        del cards[name]
    if case == "no_discharge":
        return list(cards.values())

    cards["Vvin"] = f"Vvin vin 0 pwl(0 0 0.2u {vdd})"
    cards["Venv"] = "Venv env 0 pwl(0 0 0.2u 0 1.2u 1)"
    if case in ("vin_grounded", "restart"):
        supply = f"0 0 0.2u {vdd} 3.005u {vdd} 3.015u 0"
        if case == "restart":
            supply += f" 3.055u 0 3.255u {vdd}"
            cards["Venv"] = "Venv env 0 pwl(0 0 0.2u 0 1.2u 1 3.005u 1 3.015u 0 3.255u 0 4.255u 1)"
        cards["Vvin"] = f"Vvin vin 0 pwl({supply})"
    elif case == "vin_disconnected":
        cards["Vvin"] = f"Vvin supply 0 pwl(0 0 0.2u {vdd})"
        cards["Vconnect"] = "Vconnect connect 0 pwl(0 1 3.005u 1 3.006u 0)"
        cards["Sfeed"] = "Sfeed supply vin connect 0 feed"
        cards[".model"] = ".model feed sw(vt=0.5 vh=0 ron=0.01 roff=1e12)"
    elif case in ("clk_held_high", "clkb_held_high"):
        # Select a constant while the oscillator is already at that level.
        high = case == "clk_held_high"
        interval = "3.005u 0 3.006u 1" if high else "3.015u 0 3.016u 1"
        cards["Vph"] = "Vph osc 0 pulse(0 1 0 0.5n 0.5n 9.5n 20n)"
        cards["Vhold"] = f"Vhold hold 0 pwl(0 0 {interval})"
        cards["Bph"] = f"Bph ph 0 v = (1-v(hold))*v(osc)+v(hold)*{int(high)}"
    else:
        raise ValueError(f"unknown sequence {case}")
    return list(cards.values())


def deck(pdk, case, corner, fine, nodes):
    return base.compose(pdk, CANDIDATE, CLOCK_V, corner, nodes, sources=sources(case, corner[2]),
                        tran=FINE_TRAN if fine else base.TRAN)


def build(work):
    pdk = base.find_pdk()
    pin = base.toolchain.load_pins(base.SIM)["pdk_version"]
    if pdk.version != pin:
        raise ValueError(f"batch decks require PDK {pin}, found {pdk.version}")
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy(base.PARASITICS, work)
    shutil.copy(base.FRAGMENTS / "doubler.spice", work)
    _, nodes = base.plan(CANDIDATE)
    units = []
    for case, corner, fine in points():
        name = point_id(case, corner, fine)
        (work / f"{name}.cir").write_text(deck(pdk, case, corner, fine, nodes))
        units.append(base.deck_unit(name, CANDIDATE))
    base.write_request(work, pdk, units)


def fraction_above(left, right, threshold):
    """Fraction of one linear segment strictly above a positive threshold."""
    if left <= threshold and right <= threshold:
        return 0.0
    if left >= threshold and right >= threshold:
        return 1.0
    return (max(left, right) - threshold) / abs(right - left)


def score_window(devices, time, volts, corner):
    t0 = time[0]
    report = soa.score(devices, [t - t0 for t in time], volts, corner=corner[0],
                       temp_c=corner[1], stop_time_s=base.STOP_S - t0)
    nets = {**volts, "0": [0.0] * len(time)}
    results = []
    for r in report.results:
        row = {"device": r.device, "check": r.check, "status": r.status,
               "peak_v": r.peak_v, "time_s": r.time_s + t0}
        results.append(row)
        if r.check.endswith("_forward"):
            kind, level = "screen", FORWARD_SCREEN_V
        elif r.bound_v != soa.OPEN:
            kind, level = "bound", r.bound_v
        else:
            continue

        duration, at_end = 0.0, False
        if r.peak_v > level:
            a, b = r.nets
            signed = [x - y for x, y in zip(nets[a], nets[b])]
            magnitude = soa.CHECKS[soa.DEVICES[r.model][0]][r.check][2]
            for (t1, t2), (v1, v2) in zip(pairwise(time), pairwise(signed)):
                portion = fraction_above(v1, v2, level)
                if magnitude:
                    # A transition from +V to -V crosses the safe interval.
                    portion += fraction_above(-v1, -v2, level)
                duration += (t2 - t1) * portion
            at_end = (abs(signed[-1]) if magnitude else signed[-1]) > level
        row.update(threshold=kind, threshold_v=level, above_s=duration, above_at_end=at_end)
    return {"verdict": report.verdict, "results": results}


def event_window(time, volts, start):
    """Clip at the event edge, interpolating only if it falls between samples."""
    i = bisect.bisect_left(time, start)
    if i >= len(time) or start < time[0]:
        raise waveform.WaveformError("event falls outside waveform")
    if time[i] == start:
        return time[i:], {n: v[i:] for n, v in volts.items()}
    weight = (start - time[i - 1]) / (time[i] - time[i - 1])
    return [start, *time[i:]], {n: [v[i - 1] + weight * (v[i] - v[i - 1]), *v[i:]] for n, v in volts.items()}


def check_coverage(time, max_step):
    """Interpolating or averaging across a hole in the samples is not evidence."""
    if not time or time[0] != 0:
        raise waveform.WaveformError("whole-run waveform must begin at zero")
    gap, at = max(((b - a, a) for a, b in pairwise(time)), default=(0.0, 0.0))
    if gap > max_step + GAP_TOL_S:
        raise waveform.WaveformError(f"sample gap of {gap * 1e9:.4g} ns at {at * 1e6:.6g} us "
                                     f"exceeds the {max_step * 1e9:g} ns maximum step")


def score_trace(wave, devices, nodes, case, corner, fine):
    time, volts = waveform.read(wave, nodes)
    check_coverage(time, FINE_MAX_STEP_S if fine else MAX_STEP_S)
    whole = score_window(devices, time, volts, corner)
    start = EVENT_S[case]
    t, v = event_window(time, volts, start) if start else (time, volts)
    return {"samples": len(time), "event_s": start, "vout_at_event": v["out"][0],
            "vin_at_event": v["vin"][0], "at_stop_v": {n: volts[n][-1] for n in ("out", "vin", "clk", "clkb")},
            "whole": whole, "event": score_window(devices, t, v, corner) if start else whole}


def compare_control(measured, reference):
    """Same averaging and peak windows as #5. Match rows by name, never order."""
    def checks(point):
        return {(window, row["device"], row["check"]): row
                for window, w in point["windows"].items() for row in w["results"]}

    actual, expected = checks(measured), checks(reference)
    if actual.keys() != expected.keys():
        raise waveform.WaveformError("control device/check/window coverage differs from baseline")
    worst = max(expected, key=lambda k: abs(actual[k]["peak_v"] - expected[k]["peak_v"]))
    peak_delta = abs(actual[worst]["peak_v"] - expected[worst]["peak_v"])
    status_changes = [key for key in expected if actual[key]["status"] != expected[key]["status"]]
    deltas = {key: measured[key] - reference[key] for key in ("vout_no_load", "vout_10mA")}
    return {"matches": not status_changes and max(peak_delta, *map(abs, deltas.values())) <= CONTROL_TOL_V,
            "mean_delta_v": deltas, "means_v": {key: measured[key] for key in deltas},
            "max_abs_peak_delta_v": peak_delta, "worst_window_device_pair": worst,
            "checks_compared": len(actual), "status_changes": status_changes}


def worker_pdk_problem(pdk, variant):
    """Why the PDK that ran the decks is not the pinned release, or ``None``.

    The client comparison only says the worker agrees with whichever install
    KLT stamped on the submit host, which need not be the one found here.
    """
    pin = base.toolchain.load_pins(base.SIM)["pdk_version"]
    if not pdk:
        return "batch report has no worker PDK identity"
    if pdk.get("variant") != variant:
        return f"worker PDK variant is {pdk.get('variant')}, expected {variant}"
    if pdk.get("models_staged"):
        return "worker ran staged models, so its PDK release does not identify them"
    scheme, text = pdk.get("stamp_scheme"), pdk.get("stamp_text") or ""
    if scheme == "sources-sha256":
        stamped = revision_line(text)
    elif scheme == "store-version-sha256" and text.startswith("store:"):
        stamped = text.removeprefix("store:")
    elif text:
        return f"worker PDK stamp is unreadable under scheme {scheme}"
    else:
        stamped = None
    releases = {(pdk.get("install") or {}).get("version"), stamped} - {None, ""}
    if releases != {pin}:
        return f"worker PDK release is {', '.join(sorted(releases)) or 'unknown'}, the pin is {pin}"
    return None


def verify_ngspice_version(reported, completed, minimum):
    """Check the version in the unit report against the one bound to its waveform."""
    if reported is None:
        raise waveform.WaveformError("batch unit has no reported ngspice version")
    if completed is None:
        raise waveform.WaveformError("completion record has no ngspice version")
    if reported != completed:
        raise waveform.WaveformError(
            f"reported ngspice version {reported!r} disagrees with completion record {completed!r}"
        )
    # KLT reports the version extracted from the banner, for example 47 or 47.1.
    match = re.fullmatch(r"([0-9]+)(?:\.[0-9]+)*", completed) if isinstance(completed, str) else None
    try:
        major = int(match[1]) if match else None
    except ValueError:
        major = None
    if major is None:
        raise waveform.WaveformError(f"unrecognized batch unit ngspice version {completed!r}")
    if major < minimum:
        raise waveform.WaveformError(f"batch unit ngspice {completed} is below the minimum major version {minimum}")
    return completed


def collect(work):
    out = work / "out"
    report = json.loads((out / "report.json").read_text())
    env = report.get("environment", {})
    remote = env.get("remote") or {}
    pdk = base.find_pdk()
    worker = remote.get("worker_environment") or {}
    min_ngspice = base.toolchain.load_pins(base.SIM)["ngspice_min_major"]
    environment = {"engine": env.get("engine"), "engine_version": env.get("engine_version"),
                   "ngspice_min_major": min_ngspice,
                   "client_klt_version": remote.get("client_klt_version"),
                   "runner_klt_version": remote.get("runner_klt_version"),
                   "pdk_variant": pdk.variant, "client_pdk_version": pdk.version,
                   "pdk_stamp_comparison": worker.get("pdk_stamp_comparison"),
                   "worker_pdk": worker.get("pdk")}
    problem = base.pdk_problem(environment) or worker_pdk_problem(environment["worker_pdk"], pdk.variant)
    if not remote.get("job_id") or environment["engine"] != "ngspice":
        raise ValueError("a batch ngspice job identity is required to create a sequencing record")
    units = {u["id"]: u for u in report.get("units", [])}
    baseline = {p["id"]: p for p in json.loads(BASELINE.read_text())["points"]}
    devices, nodes = base.plan(CANDIDATE)
    records = []
    for case, corner, fine in points():
        name = point_id(case, corner, fine)
        point = {"id": name, "case": case, "corner": corner, "fine": fine}
        records.append(point)
        try:
            if problem:
                raise waveform.WaveformError(problem)
            unit = units.get(name)
            if not unit or unit.get("status") != "pass":
                raise waveform.WaveformError(f"batch unit {unit.get('status') if unit else 'missing'}")
            circuit = work / f"{name}.cir"
            if circuit.read_text() != deck(pdk, case, corner, fine, nodes):
                raise waveform.WaveformError("saved deck differs from the planned stimulus")
            waves = list(out.glob(f"**/{name}/wave.dat"))
            if len(waves) != 1:
                raise waveform.WaveformError(f"expected one waveform, found {len(waves)}")
            wave = waves[0]
            done = base.verify_unit(unit, work, CANDIDATE, wave)
            point["engine_version"] = verify_ngspice_version(
                unit.get("engine_version"), done["key"].get("engine_version"), min_ngspice
            )
            trace = score_trace(wave, devices, nodes, case, corner, fine)
            if case == "control":
                reference = baseline[base.point_id(CANDIDATE, CLOCK_V, corner)]
                if unit["deck_sha256"] != reference["deck_sha256"]:
                    raise waveform.WaveformError("control deck differs from baseline")
                trace["control_comparison"] = compare_control(base.score_point(wave, devices, nodes, corner), reference)
            point.update(trace, deck_sha256=unit["deck_sha256"], wave_sha256=done["output_sha256"]["wave.dat"])
        except (waveform.WaveformError, soa.SoaError, OSError) as exc:
            point["unscored"] = str(exc).replace(str(work), "<workdir>")
    inputs = (Path(__file__).resolve(), Path(base.__file__), Path(soa.__file__), soa.LIMITS_PATH,
              Path(waveform.__file__), base.PARASITICS, base.FRAGMENTS / "doubler.spice", BASELINE,
              base.SIM / "harness/pdk.py",
              base.SIM / "pdk.json", base.SIM / "toolchain.json")
    return {"job_id": remote["job_id"], "environment": environment, "baseline": BASELINE.stem,
            "control_tolerance_v": CONTROL_TOL_V, "forward_screen_v": FORWARD_SCREEN_V,
            "sources_sha256": {str(p.relative_to(base.REPO)): base.sha(p) for p in inputs},
            "devices": {name: d.model for name, d in devices.items()},
            "stimulus": {case: {"cards": sources(case, "{VIN}"), "event_s": t} for case, t in EVENT_S.items()},
            "tran": base.TRAN, "fine_tran": FINE_TRAN, "points": records}


def hit(row):
    return row["status"] == soa.FAIL or ("threshold_v" in row and row["peak_v"] > row["threshold_v"])


def duration_ns(row):
    prefix = "≥" if row["above_at_end"] else ""
    return f"{prefix}{row['above_s'] * 1e9:.5g}"


def sensitivity(points):
    """Worst nominal fast ramp for each threshold type, compared like for like."""
    fast = [p for p in points if p["case"] == "fast_ramp"]
    fine = {tuple(p["corner"]): p for p in fast if p["fine"]}
    lines = ["| threshold | coarse point | device / pair | coarse → fine peak (V) | coarse → fine above (ns) | Δ peak (mV) | Δ above (ns) |",
             "|---|---|---|---:|---:|---:|---:|"]
    coarse = [p for p in fast if not p["fine"]]
    if len(coarse) != len(base.CORNERS) or any("unscored" in p for p in coarse):
        return ["Worst corner unresolved because the coarse grid is incomplete."]
    for kind in ("bound", "screen"):
        pairs = ((p, r) for p in coarse for r in p["whole"]["results"] if r.get("threshold") == kind)
        p, r = max(pairs, key=lambda pair: pair[1]["peak_v"] - pair[1]["threshold_v"])
        other = fine.get(tuple(p["corner"]))
        if not other or "unscored" in other:
            lines.append(f"| {kind} | {p['id']} | {r['device']} / {r['check']} | fine point unscored | — | — | — |")
            continue
        f = next(row for row in other["whole"]["results"] if
                 (row["device"], row["check"]) == (r["device"], r["check"]))
        lines.append(f"| {kind} | {p['id']} | {r['device']} / {r['check']} | {r['peak_v']:.6g} → {f['peak_v']:.6g} | "
                     f"{duration_ns(r)} → {duration_ns(f)} | {(f['peak_v'] - r['peak_v']) * 1e3:+.5g} | "
                     f"{(f['above_s'] - r['above_s']) * 1e9:+.5g} |")
    return lines


def render(meta):
    lines = [f"""# Doubler sequencing study {meta['record_id']}

Batch job `{meta['job_id']}`. The companion JSON gives the stimulus cards, hashes and all device peaks and times.
It also keeps the worker's PDK identity. A point is scored only if that release is the pinned one and
its samples are no further apart than the deck's maximum step (plus {GAP_TOL_S * 1e12:g} ps for export rounding).

## Stimuli and model

The ideal 50 MHz complementary clocks have 0.5 ns edges and 1 Ω series drive.
Their high level is the envelope times min(VIN, 3.0 V), including when VIN floats,
so grounding VIN also takes both clocks to 0. The ideal clock sources draw no current from VIN.
The supply, tracking rail, 2 nF output capacitor and switched 10 mA load are ideal.
The load ramps on at 1.60–1.65 µs and off at 2.40–2.45 µs. A 10 MΩ leak remains throughout.
The flying capacitors include the #5 plate parasitic estimate. Latch-up and parasitic
bipolar conduction remain unverified by these simulations.

| Case | Stimulus (times in µs) |
|---|---|
| control | VIN rises 0–0.2. Clocks soft-start 0.2–1.2 and soft-stop 3–3.5. The 200 Ω path to VIN closes at ~3.556. VIN ramps to ground at 4–4.4. |
| fast_ramp | Control with a 2 ns VIN rise from a discharged circuit. |
| no_discharge | Control with the discharge branch removed. |
| vin_grounded | After normal startup, drive VIN to 0 at 3.005–3.015 and hold it there. The envelope stays on; the clock level falls to 0 with VIN. |
| vin_disconnected | After normal startup, open the feed switch at 3.0055 (0.01 Ω on, 1 TΩ off). VIN floats. Clocks keep switching; they do not discharge VIN. |
| clk_held_high / clkb_held_high | After normal startup, latch the phase already high at 3.005 / 3.015. Hold it at the limited rail and the opposite driver at 0. VIN stays driven. |
| restart | After normal startup, VIN and the clock envelope fall at 3.005–3.015. Ground VIN for 40 ns, then raise it at 3.055–3.255. Clocks soft-start at 3.255–4.255. |

Only control and fast_ramp include the discharge switch. Each run ends at 4.6 µs.
Every event after startup therefore begins at no load: the 10 mA load is already off.
An outage or a stopped clock under load was not simulated.

## Corner results

Published HV |VGS| above 3.3 V is FAIL. Within the bound away from 27 °C, the gate is OFF_TEMPERATURE.
Forward-junction bias above {meta['forward_screen_v']:g} V trips the exploratory screen and retains its OPEN status.
Each count below is a device/pair that exceeded the screen in the indicated interval.

| Point | Event (µs) | VOUT at event (V) | VOUT at stop (V) | VIN at stop (V) | SOA whole / event | Junction hits whole / event |
|---|---:|---:|---:|---:|---|---:|"""]
    for p in meta["points"]:
        if "unscored" in p:
            lines.append(f"| {p['id']} | — | — | — | — | UNSCORED ({p['unscored']}) | — |")
            continue
        counts = [sum(r.get("threshold") == "screen" and hit(r) for r in p[w]["results"]) for w in ("whole", "event")]
        lines.append(f"| {p['id']} | {p['event_s'] * 1e6:g} | {p['vout_at_event']:.5f} | "
                     f"{p['at_stop_v']['out']:.5f} | {p['at_stop_v']['vin']:.5f} | "
                     f"{p['whole']['verdict']} / {p['event']['verdict']} | {counts[0]} / {counts[1]} |")
    lines += ["", f"""## Baseline control

Compared with `{meta['baseline']}` using an absolute tolerance of {meta['control_tolerance_v'] * 1000:g} mV
for both means and each device peak in all five original windows. Each checker status must agree.

| Point | No-load mean Δ (V) | 10 mA mean Δ (V) | Max absolute peak difference (V) | Checks | Match |
|---|---:|---:|---:|---:|---|"""]
    for p in meta["points"]:
        if p["case"] != "control":
            continue
        if "unscored" in p:
            lines.append(f"| {p['id']} | — | — | — | — | UNSCORED |")
            continue
        c = p["control_comparison"]
        d = c["mean_delta_v"]
        lines.append(f"| {p['id']} | {d['vout_no_load']:.5g} | {d['vout_10mA']:.5g} | "
                     f"{c['max_abs_peak_delta_v']:.5g} | {c['checks_compared']} | {c['matches']} |")
    lines += ["", """## Timestep sensitivity

The fine run reduces the maximum step from 0.25 ns to 0.05 ns. Each row selects the device
and corner with the largest signed excess over its threshold type on the coarse grid.""",
              "", *sensitivity(meta["points"]), "", """## Device excursions

Peaks are over solver samples. Durations sum the intervals strictly above the threshold
using linear crossings of signed terminal voltage between samples. A ≥ marks a lower limit
when the final sample still exceeds the threshold. The event column begins at the indicated edge.

| Point | Device / pair | Status whole / event | Threshold (V) | Whole peak (V) | Above (ns) | Event peak (V) | Above (ns) |
|---|---|---|---|---:|---:|---:|---:|"""]
    for p in meta["points"]:
        if "unscored" in p:
            continue
        for r, e in zip(p["whole"]["results"], p["event"]["results"], strict=True):
            if hit(r):
                lines.append(f"| {p['id']} | {r['device']} / {r['check']} | {r['status']} / {e['status']} | "
                             f"{r['threshold']} {r['threshold_v']:g} | {r['peak_v']:.5f} | {duration_ns(r)} | "
                             f"{e['peak_v']:.5f} | {duration_ns(e)} |")
    return "\n".join(lines) + "\n"


def record(work):
    meta = collect(work)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    rid = meta["record_id"] = f"{stamp}-{base.git('rev-parse', '--short', 'HEAD')}-sequencing"
    records = base.SIM / "topology/records"
    markdown = render(meta)
    with (records / f"{rid}.json").open("x") as handle:
        json.dump(meta, handle, separators=(",", ":"), allow_nan=False)
    with (records / f"{rid}.md").open("x") as handle:
        handle.write(markdown)
    print(records / f"{rid}.md")


if __name__ == "__main__":
    command, workdir = sys.argv[1], Path(sys.argv[2]).resolve()
    {"build": build, "record": record}[command](workdir)

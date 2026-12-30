"""Readable design handoff beside the complete, machine-readable point record."""

from hashlib import sha256
from pathlib import Path


def size_label(size):
    n = size["nmos_fingers"]
    return f"{10*n} / {25*n} µm, {size['units_per_side']} units/phase, {size['mhz']} MHz"


def driver_load(finalist):
    lines = ["| Nominal phase | Rail (V) | MHz | Average source (mA) | Loaded peak source / sink (mA) "
             "| Effective switched C (pF) |", "|---|---:|---:|---:|---:|---:|"]
    for phase, p in finalist["nominal_phases"].items():
        lines.append(f"| {phase} | {p['rail_v']:.3f} | {p['frequency_hz']/1e6:g} "
                     f"| {1e3*p['average_source_a']:.3f} "
                     f"| {1e3*p['peak_source_a']:.2f} / {1e3*p['peak_sink_a']:.2f} "
                     f"| {1e12*p['effective_switched_f']:.2f} |")
    lines += ["", "Corner maxima use a rail of min(VIN, 3.0 V), so 2.97 to 3.0 V, at the same frequency. "
              "Transient peaks cover startup to shutdown.", "",
              "| Phase | Largest value across corners | Value | Corner point |", "|---|---|---:|---|"]
    for phase, maxima in finalist["driver_maxima"].items():
        for field, item in maxima.items():
            scale, unit = (1e12, "pF") if field.endswith("_f") else (1e3, "mA")
            lines.append(f"| {phase} | {field} | {scale*item['value']:.3f} {unit} | `{item['point']}` |")
    return lines


def stress_failures(data, size):
    """Report measured grid coverage and violations, then the half-step repeat."""
    points = [r for run in data["corner_runs"].values() for r in run["points"] if r["size"] == size]
    grid = [r for r in points if not r["fine"]]
    measured = [r for r in grid if "unscored" not in r and r.get("stress")]
    lines = [f"Stress measured at {len(measured)}/{len(grid)} grid corners.", ""]
    if not measured:
        lines.append("Stress is unknown across the grid.")
    elif len(measured) < len(grid):
        lines += ["Stress is unknown at the remaining grid corners.", ""]

    found = {}
    for r in measured:
        for k in r["stress"]:
            if k["status"] == "FAIL":
                found.setdefault((k["device"], k["pair"]), {})[r["id"]] = k["peak_v"]
    if found:
        failed_points = {point for hits in found.values() for point in hits}
        lines += [f"Grid corners with a published-bound violation: {len(failed_points)}.", "",
                  "| Device | Pair | Failing grid points | Largest peak (V) | Corner point |",
                  "|---|---|---:|---:|---|"]
        for (device, pair), hits in sorted(found.items()):
            peak, point = max((voltage, point_id) for point_id, voltage in hits.items())
            lines.append(f"| {device} | {pair} | {len(hits)} | {peak:.4f} | `{point}` |")
    elif measured:
        lines.append("No device pair broke a published bound in the measured grid corners.")

    lines.append("")
    repeat = next((r for r in points if r["fine"]), None)
    if repeat is None or "unscored" in repeat or not repeat.get("stress"):
        lines.append("Half-step repeat stress is unknown (no measurement).")
    else:
        lines.append(f"Half-step repeat `{repeat['id']}` has stress verdict `{repeat['verdict']}`.")
        failures = [k for k in repeat["stress"] if k["status"] == "FAIL"]
        if failures:
            lines += ["", "| Device | Pair | Peak (V) |", "|---|---|---:|"]
            for k in failures:
                lines.append(f"| {k['device']} | {k['pair']} | {k['peak_v']:.4f} |")
        else:
            lines.append("No device pair broke a published bound in the repeat.")
    return lines


def markdown(data):
    lines = ["# Doubler sizing at 10 mA", "",
             "Clock rail min(VIN, 3.0 V), ideal 2 nF output capacitor, 0 Ω ESR. "
             "Ripple is peak to peak over eight loaded periods. Area is flying plate area only. "
             "Internal driver, level-shifter, oscillator and regulator losses are excluded. "
             "Each phase's rail charge is Q+ = ∫max(i, 0) dt, with no energy returned on a falling edge. "
             "Clock-rail current is ΣQ+ over the window duration. Efficiency is "
             "Pload / (VIN input power + rail voltage × clock-rail current): the clock current is "
             "priced at the rail voltage, not at VIN. "
             "The [method](../../sizing.md) defines the screens and the charge and power meters. "
             "[Full points, per-device checks and source hashes](points.json)", ""]
    collection_hash = data["sources_sha256"]["sim/topology/sizing_report.py"]
    renderer_hash = sha256(Path(__file__).read_bytes()).hexdigest()
    if renderer_hash != collection_hash:
        lines += ["This summary was re-rendered from the saved `points.json` with `sizing_report.py` "
                  f"(SHA-256 `{renderer_hash}`). The `sources_sha256` entry for that file identifies "
                  f"the renderer used at collection (SHA-256 `{collection_hash}`).", ""]
    chosen = data["proposed"]
    if chosen:
        lines += [f"Proposed NMOS / PMOS width per device, flying bank and clock: **{size_label(chosen['size'])}**. "
                  f"Lowest measured efficiency across the grid is {100*chosen['worst_efficiency']:.2f}% "
                  f"at `{chosen['worst_efficiency_point']}`. "
                  "Stress checks with open bounds remain INCOMPLETE."]
    else:
        lines += ["**No size proposal from this record.** See control deviations, exclusions and corner coverage below."]
    rows = data["sweep"]["points"]
    lines += ["", "## Baseline reproduction", "",
              f"Tolerance ±{data['baseline_tolerance_v']*1e3:g} mV against record `{data['baseline_record']}`.", "",
              "| Control | No load (V) | 10 mA (V) | Delta no load / 10 mA (mV) | Result |",
              "|---|---:|---:|---:|---|"]
    for row in (r for r in rows if r["control"]):
        if "unscored" in row:
            lines.append(f"| {row['id']} | — | — | — | UNSCORED {row['unscored']} |")
            continue
        v, d = row["measured_v"], row["delta_v"]
        lines.append(f"| {row['id']} | {v['vout_no_load']:.4f} | {v['vout_10mA']:.4f} "
                     f"| {1e3*d['vout_no_load']:+.2f} / {1e3*d['vout_10mA']:+.2f} "
                     f"| {'within tolerance' if row['baseline_ok'] else 'outside tolerance'} |")
    lines += ["", "## Nominal sweep", "",
              "Drift limit 1 mV. Periodic charge and KCL residuals each at most 1% of load charge.", "",
              "| Size | Mean Vout (V) | Ripple (mVpp) | η (%) | Clock rail (mA) | Plate area (mm²) "
              "| Drift (mV) | Charge / KCL error (%) | SOA | Screen |", "|---" * 10 + "|"]
    for r in (r for r in rows if not r["control"]):
        label = size_label(r["size"])
        if "unscored" in r:
            lines.append(f"| {label} | — | — | — | — | — | — | — | UNSCORED | {r['unscored']} |")
            continue
        lines.append(f"| {label} | {r['vout_v']:.4f} | {1e3*r['ripple_vpp']:.2f} | {100*r['efficiency']:.2f} "
                     f"| {1e3*r['clock_rail_a']:.2f} | {r['plate_area_mm2']:.3f} | {1e3*r['drift_v']:+.3f} "
                     f"| {100*r['periodic_charge_error']:.3f} / {100*r['kcl_error']:.3f} "
                     f"| {r['verdict']} | {', '.join(r['excluded']) or 'eligible'} |")
    lines += ["", "## Finalists and timestep sensitivity", "",
              "Each finalist requests 135 PVT/MIM points and a half-step nominal repeat. "
              "Deltas are fine minus coarse. The peak is maximum absolute gate-to-source voltage.", ""]
    if not data["finalists"]:
        lines.append("No shortlist was produced from the controls and nominal sweep.")
    for s in data["finalists"]:
        lines.append(f"- {size_label(s['size'])}. Corner screen: {'eligible' if s['eligible'] else 'excluded'}.")
        if "worst_efficiency" in s:
            lines.append(f"  Lowest sampled output at load {s['lowest_output_v']:.4f} V, "
                         f"lowest efficiency {100*s['worst_efficiency']:.2f}%.")
        if "fine_minus_nominal" in s:
            d = s["fine_minus_nominal"]
            lines.append(f"  Half-step deltas: {100*d['efficiency']:+.4f} percentage points, "
                         f"{1e3*d['ripple_vpp']:+.3f} mVpp, {1e3*d['peak_abs_vgs_v']:+.3f} mV peak |Vgs|.")
    for s in data["finalists"]:
        lines += ["", f"### Stress failures: {size_label(s['size'])}", "", *stress_failures(data, s["size"])]
        if "driver_maxima" in s and "nominal_phases" in s:
            status = "proposed size" if s == data["proposed"] else "measured finalist, not a proposed size"
            lines += ["", f"### Driver load for issue #6: {size_label(s['size'])} ({status})", "", *driver_load(s)]
    lines += ["", "## Corner coverage", ""]
    for group, run in data["corner_runs"].items():
        grid = [r for r in run["points"] if not r["fine"]]
        scored = [r for r in grid if "unscored" not in r]
        off_temp = sum(any(k["status"] == "OFF_TEMPERATURE" for k in r["stress"]) for r in scored)
        lines.append(f"- `{group}`: {len(scored)}/{len(grid)} grid points scored, "
                     f"{sum(r['verdict']=='FAIL' for r in scored)} FAIL, "
                     f"{sum(r['verdict']=='INCOMPLETE' for r in scored)} INCOMPLETE. "
                     f"{off_temp} points contain OFF_TEMPERATURE device checks.")
        for r in (r for r in run["points"] if r["fine"]):
            verdict = "UNSCORED" if "unscored" in r else r["verdict"]
            lines.append(f"  Half-step repeat: {verdict}.")
    lines += ["", "## Batch provenance", "",
              "Deck, waveform and input hashes for each point are in [points.json](points.json).", "",
              "| Request | Job ID | ngspice | klt client / runner | PDK | Worker PDK stamp | Report SHA-256 |",
              "|---" * 7 + "|"]
    for group, run in [("sweep", data["sweep"]), *data["corner_runs"].items()]:
        b = run["batch"]
        lines.append(f"| `{group}` | `{b['job_id']}` | {b['engine_version']} "
                     f"| {b['client_klt_version']} / {b['runner_klt_version']} "
                     f"| {b['worker_pdk']['variant']} {b['client_pdk_version']} "
                     f"| `{str(b['worker_pdk']['stamp_sha256'])[:12]}` ({b['pdk_stamp_comparison']['status']}) "
                     f"| `{b['report_sha256']}` |")
    return "\n".join(lines) + "\n"

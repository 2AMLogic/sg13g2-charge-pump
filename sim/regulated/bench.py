"""Run the integrated doubler and its two controls locally with the pinned PDK.

    python3 sim/regulated/bench.py <new-result-directory>
"""

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
from array import array
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
sys.path[:0] = [str(SIM), str(SIM / "clock"), str(SIM / "topology")]

import clock_bench as clock  # noqa: E402
import sizing_metrics as meters  # noqa: E402
from harness import runner, soa, toolchain  # noqa: E402
from harness.fragments import read_fragment  # noqa: E402
from harness.pdk import find_pdk  # noqa: E402

DESIGN = SIM.parent / "design/regulated"
US = 1e-6
# Positive current flows from each source into its named branch, except
# vinput and venable (ngspice's sign is current entering the positive pin).
COMMON_PROBES = "vinput venable vrefsup vrefport vleft vright vtail vbleed vdiv vpass vload".split()
RAIL_PROBES = "vbias vgate vdrivebleed".split()


@dataclass(frozen=True)
class Corner:
    mos: str
    mim: str
    temp_c: int
    vin: float


NOMINAL = Corner("mos_tt", "cap_typ", 27, 3.30)
WORST_STRESS = Corner("mos_ss", "cap_bcs", 125, 3.63)


@dataclass(frozen=True)
class Case:
    name: str
    method: str = "skip"
    qualification: bool = False
    corner: Corner = NOMINAL

    @property
    def stop_us(self):
        return 84 if self.qualification else 28

    @property
    def windows(self):
        if self.qualification:
            return {"no_load": (7, 32), "load_10mA": (36, 44), "release": (51, 76)}
        return {"light_1mA": (7, 16), "load_10mA": (20, 28)}


CASES = (Case("nominal", qualification=True), Case("hot", qualification=True, corner=WORST_STRESS),
         Case("skip"), Case("amplitude", "amplitude"), Case("interlock", "interlock"))


def circuit(case):
    substitutions = {}
    if case.method == "amplitude":
        substitutions[DESIGN / "pulse-skip.spice"] = HERE / "amplitude.spice"
    if case.method == "interlock":
        substitutions[DESIGN / "complementary.spice"] = HERE / "interlocked.spice"
    return read_fragment(DESIGN / "doubler.spice", substitutions)


def stimulus(case):
    en = "76u 2.5 76.05u 0" if case.qualification else ""
    load = ("32u 0 32.02u 10m 44u 10m 44.02u 0" if case.qualification else
            "4u 0 4.02u 1m 16u 1m 16.02u 10m")
    return f"""
Vinput vin 0 pwl(0 0 0.25u {case.corner.vin})
Venable enable 0 pwl(0 0 0.30u 0 0.35u 2.5 {en})
* Trimmed reference model. The series source returns pin current to VIN.
Vrefsup vin ref_supply 0
Bref ref_supply ref_pin V=v(vin)-min(v(vin),1.05)*v(enable)/2.5
Vrefport ref_pin ref 0
Biq ref_supply 0 I=20u*v(enable)/2.5
Rout out capout 0.05
Cout capout 0 10n
Vload out load 0
Iload load 0 pwl(0 0 {load})
"""


def deck(case, pdk, maxstep_ns):
    devices_text = circuit(case) + stimulus(case)
    devices = soa.inventory(devices_text)
    nodes = sorted(set(soa.nodes(devices)) | {"out", "vin", "en", "enable", "vdd", "clk", "clkb"})
    probes = COMMON_PROBES + ([] if case.method == "amplitude" else RAIL_PROBES)
    vectors = [*(f"v({name})" for name in nodes), *(f"i({name})" for name in probes)]
    lines = [f"* Integrated doubler -- {case.name}"]
    for family, section in (("mos", case.corner.mos), ("cap", case.corner.mim)):
        lines.extend(f'.lib "{lib}" {section}' for lib in pdk.libs_for(family))
    reslib = pdk.path / "libs.tech/ngspice/models/cornerRES.lib"
    lines += [f'.lib "{reslib}" res_typ', f".temp {case.corner.temp_c}",
              ".options method=gear maxord=2", devices_text, ".control", *runner._osdi_lines(pdk),
              "set num_threads=1", "set numdgt=12", "set wr_singlescale", "set wr_vecnames",
              "save " + " ".join(vectors), f"tran 0.5n {case.stop_us}u 0 {maxstep_ns:g}n",
              "wrdata wave.dat " + " ".join(vectors), "quit", ".endc", ".end", ""]
    return "\n".join(lines), devices, nodes, probes


def read_wave(path, nodes, probes):
    # One shared time column keeps the on-disk and in-memory tables tractable.
    with path.open() as f:
        expected = ["time", *(f"v({n})" for n in nodes), *(f"i({p})" for p in probes)]
        if f.readline().split() != expected:
            raise ValueError(f"{path}: wrong waveform columns")
        columns = [array("d") for _ in expected]
        for line in f:
            for column, token in zip(columns, line.split(), strict=True):
                value = float(token)
                if not math.isfinite(value):
                    raise ValueError(f"{path}: non-finite waveform sample")
                column.append(value)
    return columns[0], dict(zip(nodes + probes, columns[1:], strict=True))


def complete_cycles(time, waves, case, bounds):
    """Keep rise-to-rise regulation bursts (clock periods for continuous drive)."""
    t, w = meters.window(time, {k: waves[k] for k in ("clk", "en", "vdd")}, *bounds)
    run_margin = [en - vdd / 2 for en, vdd in zip(w["en"], w["vdd"])]
    # At the interlocked control's drive limit the ring can stay on for the
    # entire load plateau. There are then carrier cycles and no burst cycles.
    if case.method == "amplitude" or min(run_margin) > 0:
        kind = "clock"
        margin = [clk - vdd / 2 for clk, vdd in zip(w["clk"], w["vdd"])]
    else:
        kind = "burst"
        margin = run_margin
    rises = clock.crossings(t, margin, 0, rising=True)
    if len(rises) < 2:
        raise ValueError(f"{case.name}: no complete {kind} cycle in {bounds}")
    return rises[0], rises[-1], len(rises) - 1, kind


def phase_timing(time, waves, bounds):
    t, w = meters.window(time, {n: waves[n] for n in ("clk", "clkb", "vdd")}, *bounds)
    # Insert the knee so each margin is piecewise linear even during soft start.
    knee = clock.FLOOR_V / clock.THRESHOLD
    knees = sorted(clock.crossings(t, w["vdd"], knee, True) + clock.crossings(t, w["vdd"], knee, False))
    for at in knees:
        i = bisect_left(t, at)
        if t[i] == at:
            continue
        f = (at - t[i - 1]) / (t[i] - t[i - 1])
        for v in w.values():
            v.insert(i, v[i - 1] + f * (v[i] - v[i - 1]))
        t.insert(i, at)
    threshold = [max(clock.FLOOR_V, clock.THRESHOLD * v) for v in w["vdd"]]
    a, b = ([v - level for v, level in zip(w[n], threshold)] for n in ("clk", "clkb"))
    gaps = [clock.gap(t, a, b, 0), clock.gap(t, b, a, 0)]
    return {"window_s": bounds, "min_signed_gap_s": min(g for g in gaps if g is not None),
            "overlap_s": clock.overlaps(t, w, *bounds)["time_s"]}


def load_window(time, waves, case, bounds):
    start, stop, count, kind = complete_cycles(time, waves, case, bounds)
    t, w = meters.window(time, {n: waves[n] for n in ("out", "vin", "vinput", "enable", "venable", "vload")},
                         start, stop)
    pin = [-v * i - e * j for v, i, e, j in zip(w["vin"], w["vinput"], w["enable"], w["venable"])]
    pout = [v * i for v, i in zip(w["out"], w["vload"])]
    vin_power, load_power = meters.mean(t, pin), meters.mean(t, pout)
    if vin_power <= 0:
        raise ValueError(f"{case.name}: nonpositive input energy")
    return {"window_s": [start, stop], "cycles": count, "cycle_kind": kind, "vout_mean_v": meters.mean(t, w["out"]),
            "vout_min_v": min(w["out"]), "vout_max_v": max(w["out"]),
            "vout_end_minus_start_v": w["out"][-1] - w["out"][0],
            "input_w": vin_power, "load_w": load_power, "efficiency": load_power / vin_power}


def bias_window(time, waves, bounds):
    names = ["vleft", "vright", "vtail", "vbleed", "vdiv", "vbias", "vgate",
             "vdrivebleed", "vpass", "vrefsup", "vrefport", "venable", "vinput"]
    t, currents = meters.window(time, {n: waves[n] for n in names}, *bounds)
    currents["ref_iq"] = [s - p for s, p in zip(currents["vrefsup"], currents["vrefport"])]
    for supply in ("venable", "vinput"):
        currents[supply] = [-i for i in currents[supply]]
    branches = {n: {"mean_a": meters.mean(t, amps), "peak_abs_a": max(map(abs, amps))}
                for n, amps in currents.items()}
    return {"window_s": bounds, "branches": branches}


def divider_snapshot(w, devices, i):
    def v(node):
        return 0 if node == "0" else w[node][i]

    drops = {}
    for name in ("xrt1", "xrt2", "xrt3", "xrb"):
        a, b, _ = devices[name].nets
        drops[name] = v(a) - v(b)
    gates = {}
    for name in ("xfb", "xdiv"):
        d, g, s, b = map(v, devices[name].nets)
        gates[name] = {"vgs": g - s, "vgd": g - d, "vgb": g - b}
    return {"resistor_drop_v": drops, "gate_pairs_v": gates}


def measure(case, time, w, devices):
    report = soa.score(devices, time, w, corner=case.name, temp_c=case.corner.temp_c,
                       stop_time_s=case.stop_us * US)
    loads = {label: load_window(time, w, case, (lo * US, hi * US))
             for label, (lo, hi) in case.windows.items()}
    rail_i = w["vdd"].index(max(w["vdd"]))
    out_i = w["out"].index(max(w["out"]))
    result = {
        "method": case.method, "samples": len(time), "stop_s": time[-1], "devices": len(devices),
        "sections": [case.corner.mos, case.corner.mim, "res_typ"],
        "vin_v": w["vin"][-1], "temp_c": report.temp_c, "search_windows_us": case.windows,
        "vout_initial_v": w["out"][0], "loads": loads,
        "peak_rail": {"v": w["vdd"][rail_i], "time_s": time[rail_i]},
        "peak_out": {"v": w["out"][out_i], "time_s": time[out_i], **divider_snapshot(w, devices, out_i)},
        "timing": {"startup": phase_timing(time, w, (0, 4 * US)),
                   "load_10mA": phase_timing(time, w, loads["load_10mA"]["window_s"])},
        "soa": {"verdict": report.verdict, "counts": dict(Counter(r.status for r in report.results)),
                "pump_nmos_vgs": [{"device": r.device, "peak_v": r.peak_v, "time_s": r.time_s,
                                   "status": r.status} for r in report.results
                                  if r.check == "vgs" and r.device in ("xmn1", "xmn2")]},
    }
    if case.qualification:
        result["bias"] = {"enabled": bias_window(time, w, loads["load_10mA"]["window_s"]),
                          "disabled": bias_window(time, w, (82 * US, 84 * US))}
        _, disabled = meters.window(time, {n: w[n] for n in ("vin", "enable", "vdd", "out")},
                                    82 * US, 84 * US)
        result["bias"]["disabled"]["voltage_range_v"] = {n: [min(v), max(v)] for n, v in disabled.items()}
    return result, report


def screen(point, case):
    """Exploratory checks for this experiment. Preserve the underlying SOA verdict."""
    issues = []
    if point["soa"]["counts"].get(soa.FAIL, 0):
        issues.append("per-device SOA failure")
    if point["peak_rail"]["v"] > 3.3:
        issues.append("clock rail exceeded 3.3 V")
    if case.name == "nominal":
        for name, load in point["loads"].items():
            if not 4.8 <= load["vout_mean_v"] <= 5.2:
                issues.append(f"{name}: mean VOUT outside 4.80–5.20 V")
        issues.extend(disabled_bias_screen(point))
    return issues


def disabled_bias_screen(point):
    """Report disabled-branch screens and leave SOA verdicts to the scorer."""
    issues = []
    enabled = point["bias"]["enabled"]["branches"]
    disabled = point["bias"]["disabled"]["branches"]
    for name, off in disabled.items():
        if name != "vinput" and off["peak_abs_a"] >= 1e-9:
            issues.append(f"{name}: residual reached 1 nA")
    dc_paths = ("vleft", "vright", "vtail", "vbleed", "vdiv", "vbias", "vgate", "vdrivebleed", "ref_iq")
    for name in dc_paths:
        if disabled[name]["peak_abs_a"] >= 0.01 * abs(enabled[name]["mean_a"]):
            issues.append(f"{name}: residual reached 1% of active bias")
    return issues


def sha(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
        return h.hexdigest()


def run_case(work, case, pdk, step):
    work.mkdir()  # A fresh directory prevents scoring a stale wave on a failed retry.
    text, devices, nodes, probes = deck(case, pdk, step)
    path = work / "run.cir"
    path.write_text(text)
    log_path = work / "ngspice.log"
    with log_path.open("w") as log:
        subprocess.run(["ngspice", "-n", "-b", path.name], cwd=work, stdout=log, stderr=subprocess.STDOUT,
                       env={**os.environ, "OMP_NUM_THREADS": "1"}, check=True, timeout=3600)
    if runner._ERROR_RE.search(log_path.read_text()):
        raise RuntimeError(f"ngspice reported an error in {log_path}")
    wave = work / "wave.dat"
    time, w = read_wave(wave, nodes, probes)
    result, report = measure(case, time, w, devices)
    result.update(deck_sha256=sha(path), wave_sha256=sha(wave))
    return result, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="new output directory for decks, waves and records")
    parser.add_argument("--case", choices=[c.name for c in CASES], help="run one case")
    parser.add_argument("--maxstep-ns", type=float, default=0.5)
    args = parser.parse_args()
    if not math.isfinite(args.maxstep_ns) or args.maxstep_ns <= 0:
        parser.error("maximum step must be positive and finite")
    pdk = find_pdk()
    version = runner.ngspice_version()
    drift = toolchain.check(pdk.version, version, platform.python_version())
    if drift or pdk.missing_osdi():
        raise SystemExit(toolchain.format_drifts(drift) if drift else f"Missing OSDI: {pdk.missing_osdi()}")
    args.work.mkdir(parents=True)
    record = {"ngspice": version, "pdk": pdk.version, "variant": pdk.variant,
              "osdi_sha256": {lib.name: sha(lib) for lib in pdk.osdi_files},
              "maxstep_ns": args.maxstep_ns, "points": {}}
    with (args.work / "soa.tsv").open("x") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["case", "temp_c", "device", "model", "check", "net_a", "net_b", "peak_v",
                         "time_s", "bound_v", "bound_temp_c", "status"])
        for case in CASES:
            if args.case and case.name != args.case:
                continue
            print(f"Running {case.name}", flush=True)
            point, report = run_case(args.work / case.name, case, pdk, args.maxstep_ns)
            if case.qualification:
                point["screen_findings"] = screen(point, case)
            record["points"][case.name] = point
            for r in report.results:
                writer.writerow([case.name, r.temp_c, r.device, r.model, r.check, *r.nets, r.peak_v,
                                 r.time_s, r.bound_v, r.bound_temp_c, r.status])
            print(f"{case.name}: {report.verdict} {point['soa']['counts']}", flush=True)
    (args.work / "measurements.json").write_text(json.dumps(record, indent=2, allow_nan=False) + "\n")
    findings = [f"{name}: {msg}" for name, p in record["points"].items()
                for msg in p.get("screen_findings", [])]
    if findings:
        raise SystemExit("\n".join(findings))


if __name__ == "__main__":
    main()

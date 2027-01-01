"""Build and score the two-stage doubler sizing study. See sizing.md."""

import argparse
import datetime as dt
import itertools
import json
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

import sizing_metrics as meter
import topology_compare as topology
from harness import soa, waveform
from harness.corners import CORNER_SETS
from sizing_report import markdown

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "sizing-records"
BASELINE = HERE / "records/20261229-074037-945ae83.json"
DOUBLER = topology.FRAGMENTS / "doubler.spice"
PARASITICS = topology.PARASITICS
NOMINAL = ("tt", 27, 3.3)
CAP_CORNERS = ("cap_typ", "cap_bcs", "cap_wcs")
PVT = tuple(itertools.product(CORNER_SETS["mos"], (-40, 27, 125), (2.97, 3.3, 3.63)))
CLOCK_LIMIT_V = 3.0
FINALISTS = 2


@dataclass(frozen=True)
class Size:
    nmos_fingers: int  # parallel copies of the original 10 um unit
    units_per_side: int
    mhz: int

    @property
    def name(self):
        return f"n{self.nmos_fingers}_c{self.units_per_side}_f{self.mhz}"

    @property
    def plate_area_mm2(self):
        return 2 * self.units_per_side * 50**2 / 1e6


SIZES = tuple(Size(*axes) for axes in itertools.product((50, 100, 150), (50, 100, 150), (25, 50, 100)))


@dataclass(frozen=True)
class Point:
    size: Size
    corner: tuple = NOMINAL
    mim: str = "cap_typ"
    fine: bool = False
    control: bool = False

    @property
    def name(self):
        if self.control:
            return topology.point_id("doubler", CLOCK_LIMIT_V, self.corner)
        process, temp, vin = self.corner
        suffix = "_fine" if self.fine else ""
        return f"{self.size.name}_{process}_{temp}c_{vin:.2f}v_{self.mim}{suffix}"

    @property
    def inputs(self):
        return (PARASITICS, DOUBLER) if self.control else (PARASITICS,)

    @property
    def period_ns(self):
        return 1000 / self.size.mhz

    @property
    def load_on_ns(self):
        return 1200 + max(400, 32 * self.period_ns)

    @property
    def load_off_ns(self):
        return self.load_on_ns + max(800, 64 * self.period_ns)

    @property
    def stop_ns(self):
        return self.load_off_ns + 2200

    @property
    def step_ns(self):
        # Resolve both the 0.5 ns edges and the period at the fastest frequency.
        return min(0.125, self.period_ns / 120) / (2 if self.fine else 1)


def sized_fragment(size):
    """Scale only the multiplicities of the selected fragment's eight X cards."""
    models = {"cap_cmim": size.units_per_side, "mim_plate_par": size.units_per_side,
              "sg13_hv_nmos": size.nmos_fingers, "sg13_hv_pmos": size.nmos_fingers * 5 // 2}
    cards = []
    for line in DOUBLER.read_text().splitlines():
        if line.startswith("X"):
            model = next((word for word in line.split() if word in models), None)
            if model is None or not re.search(r" m=\d+$", line):
                raise ValueError(f"cannot size device card: {line}")
            line = re.sub(r" m=\d+$", f" m={models[model]}", line)
        cards.append(line)
    return "\n".join(cards)


def compose(pdk, point):
    if point.control:
        _, nodes = topology.plan("doubler")
        return topology.compose(pdk, "doubler", CLOCK_LIMIT_V, point.corner, nodes)
    process, temp, vin = point.corner
    p, on, off = point.period_ns, point.load_on_ns, point.load_off_ns
    root = f"$PDK_ROOT/{pdk.variant}"
    fragment = sized_fragment(point.size)
    nodes = soa.nodes(soa.inventory(PARASITICS.read_text(), fragment))
    lines = [f"* {point.name} -- sim/topology/sizing.py"]
    for family, section in (("mos", f"mos_{process}"), ("cap", point.mim)):
        for lib in pdk.libs_for(family):
            lines.append(f".lib {root}/{lib.relative_to(pdk.path)} {section}")

    # Vpump meters the complete pump output, including the PMOS bodies. The
    # two sink probes exclude Cout, giving an independent check of stored charge.
    lines += [
        f".temp {temp}", ".include plate_parasitics.spice", fragment,
        f"Vvin vin 0 pwl(0 0 200n {vin} {off+1600:g}n {vin} {off+2000:g}n 0)",
        f"Venv env 0 pwl(0 0 200n 0 1200n 1 {off+600:g}n 1 {off+1100:g}n 0)",
        f"Vph ph 0 pulse(0 1 0 0.5n 0.5n {p/2-0.5:g}n {p:g}n)",
        f"Bclk clki 0 v = v(env)*min(v(vin),{CLOCK_LIMIT_V})*v(ph)",
        f"Bclkb clkbi 0 v = v(env)*min(v(vin),{CLOCK_LIMIT_V})*(1-v(ph))",
        "Rclk clki clk 1", "Rclkb clkbi clkb 1",
        "Vpump out bus 0", f"Cout bus 0 {meter.COUT_F:g}", "Vload bus load 0",
        f"Vld ld 0 pwl(0 0 {on:g}n 0 {on+50:g}n 1 {off:g}n 1 {off+50:g}n 0)",
        f"Bload load 0 i = v(ld)*{meter.LOAD_A}*tanh(max(v(out),0)/0.2)",
        "Vaux bus aux 0", "Rleak aux 0 10meg",
        f"Vdis dis 0 pwl(0 0 {off+1150:g}n 0 {off+1160:g}n 1)",
        "Sdis aux vin dis 0 swdis", ".model swdis sw(vt=0.5 vh=0.1 ron=200 roff=1e12)",
        ".control", *(f"pre_osdi {root}/{path.relative_to(pdk.path)}" for path in pdk.osdi_files),
        "set numdgt=12", "set noaskquit",
        f"tran {point.step_ns:.12g}n {point.stop_ns:g}n 0 {point.step_ns:.12g}n",
        "setplot tran1", "let ivin = -i(vvin)",
        "let iclk = v(clki)-v(clk)", "let iclkb = v(clkbi)-v(clkb)",
        "let ipump = i(vpump)", "let iload = i(vload)", "let iaux = i(vaux)",
        "wrdata wave.dat time " + " ".join([*(f"v({n})" for n in nodes), *meter.CURRENTS]),
        ".endc", ".end", "",
    ]
    return "\n".join(lines)


def sweep_points():
    return [*(Point(Size(100, 100, 50), c, control=True) for c in topology.CORNERS),
            *(Point(s) for s in SIZES)]


def corner_points(size, mim):
    points = [Point(size, c, mim) for c in PVT]
    if mim == "cap_typ":
        points.append(Point(size, fine=True))
    return points


def build(work, pdk, points):
    pin = topology.toolchain.load_pins(topology.SIM)["pdk_version"]
    if pdk.version != pin:
        raise ValueError(f"expected SG13G2 {pin}, found {pdk.version} at {pdk.path}")
    work.mkdir(parents=True, exist_ok=True)
    decks = []
    for source in {s for p in points for s in p.inputs}:
        shutil.copyfile(source, work / source.name)
    for p in points:
        deck = p.name + ".cir"
        (work / deck).write_text(compose(pdk, p))
        decks.append({"id": p.name, "deck": deck, "inputs": [s.name for s in p.inputs],
                      "outputs": ["wave.dat"], "timeout_s": 600})
    request = {"backend": "batch", "models": {"pdk": pdk.variant}, "decks": decks,
               "options": {"max_workers": 8, "ngspice_init": ["set num_threads=1"]},
               "batch": {"job_timeout_s": 3600}}
    (work / "request.json").write_text(json.dumps(request, indent=1) + "\n")
    print(f"{len(points)} decks: {work / 'request.json'}")


def baseline_metrics(wave, p, reference):
    data = topology.score_point(wave, *topology.plan("doubler"), p.corner)
    ref = reference[p.name]
    keys = ("vout_no_load", "vout_10mA")
    delta = {k: data[k] - ref[k] for k in keys}
    return {"samples": data["samples"], "reference_v": {k: ref[k] for k in keys},
            "measured_v": {k: data[k] for k in keys}, "delta_v": delta,
            "baseline_ok": max(map(abs, delta.values())) <= meter.BASELINE_LIMIT_V,
            "scenario_verdicts": {s: w["verdict"] for s, w in data["windows"].items()}}


def score(wave, p):
    process, temp, vin = p.corner
    devices = soa.inventory(PARASITICS.read_text(), sized_fragment(p.size))
    time, signals = waveform.read(wave, (*soa.nodes(devices), *meter.CURRENTS))
    report = soa.score(devices, time, signals, corner=process, temp_c=temp, stop_time_s=p.stop_ns * 1e-9)
    metrics = meter.loaded(time, signals, period=p.period_ns * 1e-9, stop=p.load_off_ns * 1e-9,
                           rail=min(vin, CLOCK_LIMIT_V))
    return {**metrics, "samples": len(time),
            "max_step_ns": p.step_ns, "measurement_cycles": meter.CYCLES,
            "loaded_window_end_s": p.load_off_ns * 1e-9, "stop_s": p.stop_ns * 1e-9,
            "verdict": report.verdict, "peak_abs_vgs_v": max(r.peak_v for r in report.results if r.check == "vgs"),
            "stress": [{"device": r.device, "pair": r.check, "status": r.status,
                        "peak_v": r.peak_v, "time_s": r.time_s} for r in report.results],
            "excluded": meter.exclusions(metrics, report.verdict)}


def collect(work, pdk, points):
    """Only score the requested grid, on the pinned PDK and verified worker bytes."""
    report = json.loads((work / "report.json").read_text())
    env = report["environment"]
    remote = env.get("remote") or {}
    worker = remote.get("worker_environment") or {}
    worker_pdk = worker.get("pdk") or {}
    metadata = {"provider": remote.get("provider"), "job_id": remote.get("job_id"), "engine": env.get("engine"),
                "engine_version": env.get("engine_version"), "client_pdk_version": pdk.version,
                "client_klt_version": remote.get("client_klt_version"),
                "runner_klt_version": remote.get("runner_klt_version"),
                "pdk_stamp_comparison": worker.get("pdk_stamp_comparison"),
                "worker_pdk": {k: worker_pdk.get(k) for k in ("variant", "stamp_scheme", "stamp_sha256")},
                "report_sha256": topology.sha(work / "report.json")}
    if (metadata["provider"] != "aws-batch-fleet" or metadata["engine"] != "ngspice"
            or not metadata["job_id"] or topology.pdk_problem(metadata)):
        raise ValueError(f"expected a verified ngspice batch job: {metadata}")
    units = {u["id"]: u for u in report["units"]}
    if len(units) != len(report["units"]) or units.keys() - {p.name for p in points}:
        raise ValueError(f"unexpected or duplicate unit in {work}/report.json")
    baseline = json.loads(BASELINE.read_text())
    for src in (PARASITICS, DOUBLER):
        if topology.sha(src) != baseline["sources_sha256"][str(src.relative_to(topology.REPO))]:
            raise ValueError(f"{src.name} differs from the historical baseline input")
    reference = {r["id"]: r for r in baseline["points"]}
    rows = []
    for p in points:
        deck = work / (p.name + ".cir")
        if deck.read_text() != compose(pdk, p):
            raise ValueError(f"{deck} differs from regenerated deck")
        row = {"id": p.name, **asdict(p), "plate_area_mm2": p.size.plate_area_mm2,
               "deck_sha256": topology.sha(deck)}
        if p.control and row["deck_sha256"] != reference[p.name]["deck_sha256"]:
            raise ValueError(f"{p.name} differs from historical control deck")
        try:
            waves = list((work / "out").glob(f"**/{p.name}/wave.dat"))
            if p.name not in units or len(waves) != 1:
                raise ValueError(f"expected one batch unit and one waveform (found {len(waves)} waveforms)")
            wave = waves[0]
            done = topology.verify_unit(units[p.name], work, "doubler", wave, sources=p.inputs)
            row.update(baseline_metrics(wave, p, reference) if p.control else score(wave, p))
            row["wave_sha256"] = done["output_sha256"]["wave.dat"]
        except (ValueError, OSError) as exc:
            row["unscored"] = str(exc).replace(str(work), "<workdir>")
        rows.append(row)
    return {"batch": metadata, "points": rows}


def shortlist(sweep):
    rows = sweep["points"]
    if any("unscored" in r or (r["control"] and not r["baseline_ok"]) for r in rows):
        return []
    ranked = sorted((r for r in rows if not r["control"] and not r["excluded"]),
                    key=lambda r: (-r["efficiency"], r["plate_area_mm2"], r["ripple_vpp"], r["id"]))
    return [Size(**r["size"]) for r in ranked[:FINALISTS]]


def summarize_corners(size, rows):
    coarse = [r for r in rows if not r["fine"]]
    nominal = next(r for r in coarse if tuple(r["corner"]) == NOMINAL and r["mim"] == "cap_typ")
    fine = next(r for r in rows if r["fine"])
    summary = {"size": asdict(size), "eligible": all("unscored" not in r and not r["excluded"] for r in rows)}
    if all("unscored" not in r for r in coarse):
        worst = min(coarse, key=lambda r: r["efficiency"])
        summary.update(worst_efficiency=worst["efficiency"], worst_efficiency_point=worst["id"],
                       lowest_output_v=min(r["vout_min_v"] for r in coarse))
        summary["driver_maxima"] = {}
        for phase in ("iclk", "iclkb"):
            maxima = {}
            for field in ("average_source_a", "transient_peak_source_a", "transient_peak_sink_a",
                          "effective_switched_f"):
                worst = max(coarse, key=lambda r: r["phases"][phase][field])
                maxima[field] = {"value": worst["phases"][phase][field], "point": worst["id"]}
            summary["driver_maxima"][phase] = maxima
    if "unscored" not in nominal and "unscored" not in fine:
        summary["fine_minus_nominal"] = {k: fine[k] - nominal[k]
                                          for k in ("efficiency", "ripple_vpp", "peak_abs_vgs_v")}
        summary["nominal_phases"] = nominal["phases"]
    return summary


def study(action, work, pdk):
    initial = sweep_points()
    if action == "build":
        build(work / "sweep", pdk, initial)
        return
    sweep = collect(work / "sweep", pdk, initial)
    finalists = shortlist(sweep)
    groups = {}
    summaries = []
    for size in finalists:
        rows = []
        for mim in CAP_CORNERS:
            name = f"{size.name}_{mim}"
            points = corner_points(size, mim)
            if action == "corners":
                build(work / name, pdk, points)
            else:
                groups[name] = collect(work / name, pdk, points)
                rows.extend(groups[name]["points"])
        if action == "record":
            summaries.append(summarize_corners(size, rows))
    if action == "corners":
        if not finalists:
            raise ValueError("no shortlist: check all controls, sweep coverage and screening limits")
        return
    eligible = [s for s in summaries if s["eligible"]]
    # Both finalists must have complete measurements before comparing their worst corners.
    complete = all("unscored" not in r for g in groups.values() for r in g["points"])
    proposed = max(eligible, key=lambda s: s["worst_efficiency"]) if eligible and complete else None
    sources = [Path(__file__), Path(meter.__file__), Path(topology.__file__),
               HERE / "sizing_report.py", HERE / "sizing.md", topology.SIM / "pdk.json",
               topology.SIM / "toolchain.json", DOUBLER, PARASITICS, BASELINE,
               *sorted((topology.SIM / "harness").glob("*.py")), soa.LIMITS_PATH]
    evidence = {
        "baseline_record": BASELINE.stem, "baseline_tolerance_v": meter.BASELINE_LIMIT_V,
        "cout_f": meter.COUT_F, "esr_ohm": 0, "target_load_a": meter.LOAD_A,
        "drift_limit_v": meter.DRIFT_LIMIT_V, "relative_charge_limit": meter.BALANCE_LIMIT,
        "method": (HERE / "sizing.md").read_text(), "sweep": sweep, "corner_runs": groups,
        "finalists": summaries, "proposed": proposed,
        "sources_sha256": {str(p.relative_to(topology.REPO)): topology.sha(p) for p in sources},
    }
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = RECORDS / f"{stamp}-{topology.git('rev-parse', '--short', 'HEAD')}"
    data = json.dumps(evidence, separators=(",", ":"), allow_nan=False)
    summary = markdown(evidence)
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "points.json").write_text(data + "\n")
    (dest / "summary.md").write_text(summary)
    print(dest / "summary.md")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("build", "corners", "record"))
    cli.add_argument("work", type=Path)
    args = cli.parse_args()
    study(args.action, args.work.resolve(), topology.find_pdk())

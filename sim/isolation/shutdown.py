"""Shutdown, isolation and restart study of the protected doubler (issue #36).

    python3 sim/isolation/shutdown.py build <workdir>      # decks + klt sim request
    for j in faults long current; do       # one batch job each
      klt sim <workdir>/request-$j.json -o <workdir>/out-$j --wait-for-capacity 600 --report-out <workdir>/out-$j/report.json
    done
    python3 sim/isolation/shutdown.py record <workdir>     # score and write a record

For a local replay, use `build ... --local`, run the generated requests
with `klt sim --backend local-parallel` and the same pinned PDK, then use
`record ... --local`. By default, recording requires every planned trace
to be scored. Use `record ... --partial` to save an incomplete replay for
diagnosis.

The circuit is design/regulated/doubler.spice with its real drivers. Every
transient is scored by sim/harness/soa.py over the whole trace and again from
the event edge.
"""

import argparse
import bisect
import csv
import datetime as dt
import gzip
import io
import json
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
REPO = SIM.parent
sys.path[:0] = [str(SIM / "regulated"), str(SIM)]

import bench as regulated  # noqa: E402  (sim/regulated/bench.py)
from sequencing import check_coverage, verify_ngspice_version, worker_pdk_problem  # noqa: E402
from topology_compare import check_unit  # noqa: E402
from harness import soa, toolchain  # noqa: E402
from harness.pdk import find_pdk  # noqa: E402

US = 1e-6
EVENT_US = 8.0          # the pump has reached its output before every event
LOAD_US = 6.0           # 10 mA applied this early in the loaded variants
SCREEN_V = 0.3          # DR-0002 proposal; exploratory, not a bound
OUTPUT_ESR_OHM = 0.05
DISCHARGED_V = 0.1      # proposed discharge threshold
FALL_US = 0.01          # 10 ns supply and enable falls
REGULATION_EVENT_US = 76.0
REGULATION_MAXSTEP_NS = 0.5
FORWARD_LEAK_CASE = "leak_in_out_long"
FORWARD_LEAK_WINDOWS_US = ((25, 30), (90, 100), (480, 490), (490, 500))
REVERSE_LEAK_WINDOWS_US = ((25, 27.5), (27.5, 30))
# The review varied the start as well as the solver step to reproduce the
# vulnerable pre-fall phase at each resolution.
PHASE_FALLS = {
    "vin_phase_half_ns": (7.97930, 0.5),
    "vin_phase_quarter_ns": (8.00000, 0.25),
    "vin_phase_eighth_ns": (7.99545, 0.125),
    # Also move the edge across the protection circuit's clock period at a
    # fixed step so a change in start phase cannot be mistaken for convergence.
    "vin_phase_transition": (7.938, 0.25),
    "vin_phase_complement": (7.972, 0.25),
}
AFTER_DISABLE_FALL_US = 200.0
CRAIL_F = 1e-9          # modeled VIN node capacitance, disconnected case

CORNERS = {
    "tt27": ("mos_tt", "cap_typ", 27, 3.30),
    "ss125": ("mos_ss", "cap_bcs", 125, 3.63),
    "ffm40": ("mos_ff", "cap_wcs", -40, 3.63),
}
FAULTS = ("disable", "vin_zero", "abrupt", "vin_slow", "vin_disc", "restart", "restart_en_held",
          "restart_fast", "reenable", "clk_high", "clkb_high", "fast_ramp", "long_off", "early_fall", "disc_restart")
RECONNECT_US = 40.0     # the opened feed closes again, after discharge
EARLY_US = 2.0          # supply lost while the output is still ramping
PROBES = "vinput venable viso vdis vload vpass vdrivebleed".split()
KEY_NODES = ("vin", "enable", "en", "out", "a", "b", "vpump", "vdd", "clk", "clkb", "vhold", "dg", "uvok", "gi", "ng", "drive")


@dataclass(frozen=True)
class Run:
    case: str
    corner: str          # key of CORNERS, or <mos>_<temp>_<vin>
    load: bool = False

    @property
    def name(self):
        return f"{self.case}_{'load' if self.load else 'noload'}_{self.corner}"

    @property
    def pvt(self):
        if self.corner in CORNERS:
            return CORNERS[self.corner]
        mos, temp, vin = self.corner.split("-")
        return f"mos_{mos}", "cap_typ", int(temp), float(vin)

    @property
    def stop_us(self):
        return {"long_off": 100, "clk_high": 14, "clkb_high": 14, "vin_slow": 18, "fast_ramp": 10,
                "current": 200, "vin_disc": 40, "disc_restart": 55, "early_fall": 10, FORWARD_LEAK_CASE: 500, "leak_out_in": 30, "held_out_cold": 12,
                "after_disable_fall": 201}.get(self.case, 14)

    @property
    def event_us(self):
        if self.case == "early_fall":
            return EARLY_US
        if self.case in PHASE_FALLS:
            return PHASE_FALLS[self.case][0]
        if self.case == "after_disable_fall":
            return AFTER_DISABLE_FALL_US
        return 0.0 if self.case in ("fast_ramp", "held_out_cold") else EVENT_US

    @property
    def maxstep_ns(self):
        if self.case in PHASE_FALLS:
            return PHASE_FALLS[self.case][1]
        # The clock is stopped for nearly all of these long runs.
        return 2.0 if self.case in ("current", "after_disable_fall", FORWARD_LEAK_CASE) else 0.5

    @property
    def probes(self):
        if self.case.startswith("leak"):
            return [*PROBES, "vhs", "vdiv"]
        return PROBES


def runs():
    for case in FAULTS:
        for corner in CORNERS:
            for load in (False, True):
                yield Run(case, corner, load)
    for mos in ("tt", "ss", "ff"):
        for temp in (27, 125):
            for vin in (2.97, 3.30, 3.63):
                yield Run("current", f"{mos}-{temp}-{vin:.2f}")
    for corner in CORNERS:
        yield Run(FORWARD_LEAK_CASE, corner)
        yield Run("leak_out_in", corner)
    for case in PHASE_FALLS:
        yield Run(case, "ff-27-2.97")
    yield Run("after_disable_fall", "ff-125-3.63")
    # Unsupported external bias, included to bound the block's operation.
    yield Run("held_out_cold", "tt27")


def pwl(*points):
    return "pwl(" + " ".join(f"{t:.9g}u {v:g}" if t else f"0 {v:g}" for t, v in points) + ")"


def supplies(run):
    """(VIN points, EN points) in microseconds and volts."""
    vin, e, f = run.pvt[3], EVENT_US, FALL_US
    up = [(0, 0), (0.25, vin)]
    on = [(0, 0), (0.30, 0), (0.35, 2.5)]
    off = [(e, 2.5), (e + f, 0)]
    cut = [(e, vin), (e + f, 0)]
    again = [(e + 0.05, 0), (e + 0.25, vin)]
    case = run.case
    if case in ("disable", "current", FORWARD_LEAK_CASE):
        return up, on + off
    if case in PHASE_FALLS:
        return up + [(run.event_us, vin), (run.event_us + 0.025, 0)], on
    if case == "after_disable_fall":
        return up + [(run.event_us, vin), (run.event_us + f, 0)], on + off
    if case in ("vin_zero", "long_off"):
        return up + cut, on
    if case in ("abrupt", "leak_out_in"):
        return up + cut, on + off
    if case == "vin_slow":
        return up + [(e, vin), (e + 5, 0)], on
    if case == "restart":
        return up + cut + again, on + off + [(e + 0.30, 0), (e + 0.35, 2.5)]
    if case == "restart_en_held":
        return up + cut + again, on
    if case == "restart_fast":
        return up + cut + [(e + 0.05, 0), (e + 0.052, vin)], on
    if case == "reenable":
        return up, on + off + [(e + 0.5, 0), (e + 0.55, 2.5)]
    if case in ("clk_high", "clkb_high"):
        return up + [(e + 2, vin), (e + 2 + f, 0)], on
    if case == "fast_ramp":
        return [(0, 0), (0.002, vin)], on
    if case in ("vin_disc", "disc_restart"):
        return up, on
    if case == "early_fall":
        return up + [(EARLY_US, vin), (EARLY_US + f, 0)], on
    if case == "held_out_cold":
        return [(0, 0), (1, 0)], [(0, 0), (1, 0)]
    raise ValueError(case)


def stimulus(run):
    vin_points, en_points = supplies(run)
    feed = "vin"
    lines = []
    if run.case in ("vin_disc", "disc_restart"):
        feed = "supply"
        link = [(0, 1), (EVENT_US, 1), (EVENT_US + 0.001, 0)]
        if run.case == "disc_restart":
            link += [(RECONNECT_US, 0), (RECONNECT_US + 0.001, 1)]
        lines += [f"Vconn conn 0 {pwl(*link)}",
                  "Sfeed supply vin conn 0 feed", ".model feed sw(vt=0.5 vh=0 ron=0.01 roff=1e12)",
                  f"Cvin vin 0 {CRAIL_F:g}"]
    load = pwl((0, 0), (LOAD_US, 0), (LOAD_US + 0.02, 0.01 if run.load else 0))
    if run.case == "early_fall":
        load = pwl((0, 0), (1, 0), (1.02, 0.01 if run.load else 0))
    if run.case == "fast_ramp":
        load = pwl((0, 0.01 if run.load else 0), (1, 0.01 if run.load else 0))
    lines += [
        f"Vinput {feed} 0 {pwl(*vin_points)}",
        f"Venable enable 0 {pwl(*en_points)}",
        "* Trimmed reference model, as in sim/regulated/bench.py.",
        "Vrefsup vin ref_supply 0",
        "Bref ref_supply ref_pin V=v(vin)-min(v(vin),1.05)*v(enable)/2.5",
        "Vrefport ref_pin ref 0",
        "Biq ref_supply 0 I=20u*v(enable)/2.5*min(max(v(vin),0),1)",
        f"Rout out capout {OUTPUT_ESR_OHM:g}",
        "Cout capout 0 10n",
        "* The load sink stops drawing below 1 V so it cannot drive out negative.",
        "Vload out load 0",
        f"Vilim ilim 0 {load}",
        "Bload load 0 I=v(ilim)*min(max(v(load),0),1)",
    ]
    if run.case in (FORWARD_LEAK_CASE, "leak_out_in", "held_out_cold"):
        level, at = {FORWARD_LEAK_CASE: (0, 16), "leak_out_in": (5.0, 7.9), "held_out_cold": (5.0, 1)}[run.case]
        # Connect an ideal source to out. In leak_out_in it takes over at the
        # regulated level, before VIN and EN fall.
        lines += [f"Vhs hs 0 {level}", f"Vhc hc 0 {pwl((0, 0), (at, 0), (at + 0.01, 1))}",
                  "Sh hs out hc 0 hold", ".model hold sw(vt=0.5 vh=0 ron=1 roff=1e12)"]
    return "\n".join(lines)


def circuit(run):
    text = regulated.circuit(regulated.Case("protected"))
    if run.case in ("clk_high", "clkb_high"):
        # Override the two phase-logic inputs from EVENT_US. Six inversions
        # follow each phase inverter, so clk high means cka low.
        high_a = 0 if run.case == "clk_high" else 1
        text, n = re.subn(r"(?mi)^XphaseA cka ", "XphaseA ckaf ", text)
        text, m = re.subn(r"(?mi)^XphaseB ckb ", "XphaseB ckbf ", text)
        if (n, m) != (1, 1):
            raise ValueError("phase override did not match the driver fragment")
        text += f"""
Vstop stop 0 {pwl((0, 0), (EVENT_US, 0), (EVENT_US + 0.001, 1))}
Bcka ckaf 0 V=v(cka)*(1-v(stop))+v(vdd)*v(stop)*{high_a}
Bckb ckbf 0 V=v(ckb)*(1-v(stop))+v(vdd)*v(stop)*{1 - high_a}
"""
    return text


def plan(run):
    text = circuit(run) + "\n" + stimulus(run)
    devices = soa.inventory(text)
    nodes = set(soa.nodes(devices)) | set(KEY_NODES)
    if run.case == FORWARD_LEAK_CASE:
        nodes.add("capout")
    nodes = sorted(nodes)
    return text, devices, nodes


def deck(pdk, run):
    mos, mim, temp, _ = run.pvt
    text, _, nodes = plan(run)
    root = f"$PDK_ROOT/{pdk.variant}"
    rel = lambda p: f"{root}/{Path(p).relative_to(pdk.path)}"
    lines = [f"* {run.name} -- generated by sim/isolation/shutdown.py"]
    for family, section in (("mos", mos), ("cap", mim)):
        lines += [f".lib {rel(lib)} {section}" for lib in pdk.libs_for(family)]
    lines.append(f".lib {root}/libs.tech/ngspice/models/cornerRES.lib res_typ")
    vectors = " ".join([*(f"v({n})" for n in nodes), *(f"i({p})" for p in run.probes)])
    # The plate-parasitic include is already inlined by read_fragment.
    lines += [f".temp {temp}", # Default reltol aborts ("timestep too small") on stopped-clock decks.
              ".options method=gear maxord=2 itl4=100 reltol=3e-4", text, ".control",
              *[f"pre_osdi {rel(p)}" for p in pdk.osdi_files], "set num_threads=1", "set numdgt=12", "set wr_singlescale",
              "set wr_vecnames", "set noaskquit", f"save {vectors}",
              f"tran 0.5n {run.stop_us}u 0 {run.maxstep_ns:g}n", f"wrdata wave.dat {vectors}", ".endc", ".end", ""]
    return "\n".join(lines)


def regulation_deck(pdk, case):
    """The #35 qualification sequence with the isolator in the path."""
    text = regulated.deck(case, pdk, REGULATION_MAXSTEP_NS)[0]
    text = text.replace(str(pdk.path), f"$PDK_ROOT/{pdk.variant}").replace('"', "")
    return text


def build(work, *, local=False):
    pdk = find_pdk()
    pin = toolchain.load_pins(SIM)["pdk_version"]
    if pdk.version != pin:
        raise SystemExit(f"batch decks require PDK {pin}, found {pdk.version}")
    work.mkdir(parents=True)
    if local:
        (work / "pdk-models.json").write_text(json.dumps(pdk_model_hashes(pdk), indent=2) + "\n")
    decks = {run.name: deck(pdk, run) for run in runs()}
    decks.update({f"regulation_{c.name}": regulation_deck(pdk, c)
                  for c in regulated.CASES if c.qualification})
    for name, text in decks.items():
        (work / f"{name}.cir").write_text(text)
    # Separate jobs keep each one inside the batch job timeout.
    for job, names in batches(decks).items():
        units = [{"id": n, "deck": f"{n}.cir", "outputs": ["wave.dat"], "timeout_s": 3400} for n in names]
        request = {"backend": "batch", "models": {"pdk": pdk.variant}, "decks": units,
                   "options": {"max_workers": 8, "threads_per_worker": 1},
                   "batch": {"job_timeout_s": 3600}}
        (work / f"request-{job}.json").write_text(json.dumps(request, indent=1))
        print(f"{job}: {len(units)} decks")


def batches(decks):
    jobs = {"faults": [], "long": [], "current": []}
    for name in decks:
        key = "current" if name.startswith(("current", "disc_restart", "after_disable_fall", "leak_in_out")) else (
            "long" if name.startswith(("long_off", "regulation")) else "faults")
        jobs[key].append(name)
    return jobs


# --------------------------------------------------------------------------
# Scoring

def at(time, values, t):
    """Linear interpolation of one waveform at time t."""
    i = bisect.bisect_left(time, t)
    if i == 0:
        return values[0]
    if i >= len(time):
        return values[-1]
    f = (t - time[i - 1]) / (time[i] - time[i - 1])
    return values[i - 1] + f * (values[i] - values[i - 1])


def span(time, lo, hi):
    return bisect.bisect_left(time, lo - 1e-15), bisect.bisect_right(time, hi + 1e-15)


def mean(time, values, lo, hi):
    i, j = span(time, lo, hi)
    area = sum((time[k + 1] - time[k]) * (values[k] + values[k + 1]) / 2 for k in range(i, j - 1))
    return area / (time[j - 1] - time[i])


def settle_time(time, values, start, level):
    """First time after start from which |values| stays at or below level, or None."""
    i = bisect.bisect_left(time, start)
    for k in range(len(time) - 1, i - 1, -1):
        if abs(values[k]) > level:
            return None if k == len(time) - 1 else time[k + 1]
    return time[i]


def stress_rows(devices, time, waves, start, stop, *, whole=None, **args):
    if whole is None:
        whole = soa.score(devices, time, waves, stop_time_s=stop, **args)
    i = bisect.bisect_left(time, start)
    # The event window starts at the last sample before the edge.
    i = max(i - 1, 0)
    event = soa.score(devices, [t - time[i] for t in time[i:]], {n: v[i:] for n, v in waves.items()},
                      stop_time_s=stop - time[i], **args) if i else whole
    rows = []
    for w, e in zip(whole.results, event.results, strict=True):
        rows.append((w.device, w.model, w.check, w.status, w.peak_v, w.time_s,
                     e.status, e.peak_v, e.time_s + time[i]))
    return rows


def clock_resume(time, waves, after):
    """First full phase rise in a burst with both enables high."""
    low = set()
    first = None
    for k in range(bisect.bisect_left(time, after), len(time)):
        rail = waves["vdd"][k]
        if rail < 1 or waves["enable"][k] < 2 or waves["en"][k] < 0.7 * rail:
            low.clear()
            first = None
            continue
        for phase in ("clk", "clkb"):
            voltage = waves[phase][k]
            if voltage < 0.3 * rail:
                low.add(phase)
            elif voltage > 0.7 * rail and phase in low:
                low.remove(phase)
                if first is None:
                    first = (phase, time[k])
                elif first[0] != phase and first[1] < time[k]:
                    return first[1]
    return None


def leakage(run, time, waves):
    """Measure signed current entering the receiving terminal's clamp."""
    forward = run.case == FORWARD_LEAK_CASE
    terminal = waves["vhs" if forward else "vinput"]
    windows = FORWARD_LEAK_WINDOWS_US if forward else REVERSE_LEAK_WINDOWS_US
    # I(Rout) accounts for the external output capacitor. Internal storage
    # is still settling if the clamp, isolator and output branches do not balance.
    cap = [(out - plate) / OUTPUT_ESR_OHM for out, plate in zip(waves["out"], waves["capout"])] if forward else None
    readings = []
    for bounds in windows:
        lo, hi = (t * US for t in bounds)
        k, m = span(time, lo, hi)
        item = {"window_us": bounds, "mean_a": mean(time, terminal, lo, hi),
                "min_a": min(terminal[k:m]), "max_a": max(terminal[k:m]),
                "isolation_mean_a": mean(time, waves["viso"], lo, hi),
                "discharge_mean_a": mean(time, waves["vdis"], lo, hi)}
        if forward:
            item.update(cap_mean_a=mean(time, cap, lo, hi), feedback_mean_a=mean(time, waves["vdiv"], lo, hi))
            item["internal_residual_a"] = (item["isolation_mean_a"] - item["mean_a"] - item["discharge_mean_a"]
                                           - item["feedback_mean_a"] - item["cap_mean_a"])
        readings.append(item)
    early, late = readings[-2:]
    # 5 nA is 1% of the proposed leakage limit. Allow a 2% relative
    # tolerance for larger currents so an over-limit result can also settle.
    tolerance = max(5e-9, 0.02 * abs(late["mean_a"]))
    settled = max(early["max_a"], late["max_a"]) - min(early["min_a"], late["min_a"]) <= tolerance
    return {"direction": "in->out" if forward else "out->in",
            "bias": {name: at(time, waves[name], run.stop_us * US) for name in ("out", "vin")},
            "windows": readings, "settled": settled, "settling_tolerance_a": tolerance}


def measure(run, time, waves, devices):
    _, _, temp, _ = run.pvt
    rows = stress_rows(devices, time, waves, run.event_us * US, run.stop_us * US,
                       corner=run.corner, temp_c=temp)
    state = lambda t: {n: round(at(time, waves[n], t), 4) for n in KEY_NODES}
    stop = run.stop_us * US
    event = run.event_us * US
    fails = [r for r in rows if r[3] == soa.FAIL]
    screen = [{"device": r[0], "check": r[2], "whole_v": round(r[4], 3), "event_v": round(r[7], 3)}
              for r in rows if r[2].endswith("_forward") and r[4] > SCREEN_V]
    point = {
        "case": run.case, "corner": run.corner, "load": run.load, "pvt": run.pvt, "stop_us": run.stop_us,
        "event_us": run.event_us, "samples": len(time),
        "counts": {s: sum(r[3] == s for r in rows) for s in (soa.FAIL, soa.OPEN, soa.OFF_TEMPERATURE, soa.PASS)},
        "fail": [{"device": r[0], "check": r[2], "peak_v": round(r[4], 3), "time_us": r[5] / US} for r in fails],
        "screen": screen,
        "max_hv_vgs": max(((round(r[4], 3), r[0]) for r in rows if r[2] == "vgs")),
        "at_event": state(max(event - 1e-9, 0)), "at_stop": state(stop),
    }
    if run.case.startswith("restart") or run.case in ("reenable", "disc_restart"):
        back = {"restart": 8.05, "restart_en_held": 8.05, "restart_fast": 8.05, "reenable": 8.5,
                "disc_restart": RECONNECT_US}[run.case] * US
        resume = clock_resume(time, waves, back)
        point["at_return"] = state(back)
        point["clock_resume_us"] = None if resume is None else resume / US
        point["at_resume"] = None if resume is None else state(resume)
    if run.case in ("clk_high", "clkb_high"):
        point["stopped_state"] = state(9.9 * US)  # stopped, before VIN falls
    if run.case == "current":
        k, m = span(time, stop - 10 * US, stop)
        point["rail_branches_peak_a"] = {n: max(map(abs, waves[n][k:m])) for n in ("vpass", "vdrivebleed")}
    if run.case in ("vin_disc", "disc_restart"):
        point["vin_of_t"] = {f"{d:g}": round(at(time, waves["vin"], event + d * US), 4)
                             for d in (0, 0.01, 0.03, 0.1, 0.3, 1, 3, 10, 30)}
    if run.case in ("disable", "current"):
        t_done = settle_time(time, waves["out"], event, DISCHARGED_V)
        lo, hi = stop - (10 if run.case == "current" else 1) * US, stop
        i, j = span(time, event, stop)
        k, m = span(time, lo, hi)
        supply = [-x for x in waves["vinput"]]
        point["discharge"] = {
            "start_v": at(time, waves["out"], event), "threshold_v": DISCHARGED_V,
            "time_us": None if t_done is None else (t_done - event) / US,
            "residual_window_us": [lo / US, hi / US], "residual_peak_v": max(map(abs, waves["out"][k:m])),
            "path_peak_a": max(map(abs, waves["vdis"][i:j])),
            "transient_supply_peak_a": max(supply[i:j]),
        }
        point["supply"] = {
            "window_us": [lo / US, hi / US], "mean_a": mean(time, supply, lo, hi),
            "min_a": min(supply[k:m]), "max_a": max(supply[k:m]),
            "first_half_a": mean(time, supply, lo, (lo + hi) / 2), "second_half_a": mean(time, supply, (lo + hi) / 2, hi),
            "enable_pin_a": mean(time, [-x for x in waves["venable"]], lo, hi),
        }
    if run.case.startswith("leak"):
        point["leak"] = leakage(run, time, waves)
    if run.case in PHASE_FALLS:
        point.update(fall_us=0.025, maxstep_ns=run.maxstep_ns)
    if run.case == "after_disable_fall":
        point.update(fall_us=FALL_US, maxstep_ns=run.maxstep_ns)
        point["at_disable"] = state(EVENT_US * US - 1e-9)
    return point, rows


def pdk_model_hashes(pdk):
    """Snapshot the local pinned install before and after a local replay."""
    models = pdk.path / "libs.tech/ngspice/models"
    files = [*sorted(p for p in models.rglob("*") if p.is_file()), *pdk.osdi_files]
    return {f"$PDK_ROOT/{pdk.variant}/{p.relative_to(pdk.path)}": regulated.sha(p) for p in files}


def verified_wave(work, output, unit, planned_deck, minimum_version):
    """Bind the waveform to the worker completion and to the current plan."""
    name = unit["id"]
    if (work / f"{name}.cir").read_text() != planned_deck:
        raise ValueError("saved deck differs from the planned deck")
    found = list(output.glob(f"**/{name}/wave.dat"))
    if len(found) != 1:
        raise ValueError(f"expected one waveform, found {len(found)}")
    wave = found[0]
    # The circuit fragments are inlined, so there are no separate worker inputs.
    done = check_unit(unit, work, wave, ())
    version = verify_ngspice_version(unit.get("engine_version"), done["key"].get("engine_version"),
                                     minimum_version)
    return wave, {"deck_sha256": unit["deck_sha256"], "wave_sha256": done["output_sha256"]["wave.dat"],
                  "engine_version": version}


def checked_trace(wave, nodes, probes, maxstep_ns):
    time, waves = regulated.read_wave(wave, nodes, probes)
    check_coverage(time, maxstep_ns * 1e-9)
    return time, waves


def regulation_point(case, wave, pdk):
    _, devices, nodes, probes = regulated.deck(case, pdk, REGULATION_MAXSTEP_NS)
    time, waves = checked_trace(wave, nodes, probes, REGULATION_MAXSTEP_NS)
    point, report = regulated.measure(case, time, waves, devices)
    rows = stress_rows(devices, time, waves, REGULATION_EVENT_US * US, case.stop_us * US, whole=report,
                       corner=case.name, temp_c=case.corner.temp_c)
    point["screen_findings"] = regulated.screen(point, case)
    if case.name != "nominal":
        point["screen_findings"].extend(regulated.disabled_bias_screen(point))
    names = [n for n in point["bias"]["disabled"]["branches"] if n in waves and n != "vinput"]
    settle = {}
    for n in names:
        settle[n] = []
        for lo in range(76, 84):
            i, j = span(time, (lo + (0.1 if lo == 76 else 0)) * US, (lo + 1) * US)
            settle[n].append(max(map(abs, waves[n][i:j])))
    point["settling_peak_a_per_us_from_76"] = settle
    point["event_us"] = REGULATION_EVENT_US
    point["fail"] = [{"device": r.device, "check": r.check, "peak_v": round(r.peak_v, 3), "time_us": r.time_s / US}
                     for r in report.results if r.status == soa.FAIL]
    point["screen"] = [{"device": r[0], "check": r[2], "whole_v": round(r[4], 3), "event_v": round(r[7], 3)}
                       for r in rows if r[2].endswith("_forward") and r[4] > SCREEN_V]
    return point, rows


def score_run(job):
    """Verify and score one run of either bench in a worker process."""
    name, run, work, output, unit, pdk, minimum_version = job
    try:
        if not unit:
            raise ValueError("simulation unit missing")
        if unit.get("status") != "pass":
            raise ValueError(f"simulation unit is {unit.get('status')}")
        is_fault = isinstance(run, Run)
        text = deck(pdk, run) if is_fault else regulation_deck(pdk, run)
        wave, provenance = verified_wave(work, output, unit, text, minimum_version)
        if is_fault:
            _, devices, nodes = plan(run)
            time, waves = checked_trace(wave, nodes, run.probes, run.maxstep_ns)
            point, rows = measure(run, time, waves, devices)
        else:
            point, rows = regulation_point(run, wave, pdk)
    except (ValueError, OSError) as exc:
        return name, {"unscored": str(exc).replace(str(work), "<workdir>")}, []
    point.update(provenance)
    return name, point, rows


def collect_units(work, pdk, local):
    local_models = pdk_model_hashes(pdk) if local else {}
    if local and json.loads((work / "pdk-models.json").read_text()) != local_models:
        raise SystemExit("the local PDK model files changed since deck generation")
    # Each ngspice report lives in out-<job>/report.json.
    remotes, local_versions, units, outputs = [], set(), {}, {}
    pending_outputs = []
    for output in sorted(work.glob("out-*")):
        path = output / "report.json"
        if not path.is_file():
            if local:
                pending_outputs.append(output)
            continue
        report = json.loads(path.read_text())
        env = report.get("environment", {})
        remote = env.get("remote") or {}
        if env.get("engine") != "ngspice":
            raise SystemExit(f"{path.parent.name}: expected an ngspice report")
        if local:
            if remote or report.get("backend") not in ("local", "local-parallel"):
                raise SystemExit(f"{path.parent.name}: expected a local report")
            local_versions.add(env["klt_version"])
        else:
            if not remote.get("job_id"):
                raise SystemExit(f"{path.parent.name}: a batch ngspice job identity is required")
            worker = remote.get("worker_environment") or {}
            stamp = (worker.get("pdk_stamp_comparison") or {}).get("status")
            problem = worker_pdk_problem(worker.get("pdk"), pdk.variant)
            if stamp != "match" or problem:
                raise SystemExit(f"PDK not verified against the pin: {problem or stamp}")
            remotes.append(remote)
        for unit in report.get("units", []):
            name = unit["id"]
            if name in units:
                raise SystemExit(f"duplicate simulation unit: {name}")
            units[name] = unit
            outputs[name] = path.parent
    # KLT writes each local completion atomically before writing its job
    # report. An in-progress replay can publish only those completed units.
    for output in pending_outputs:
        for path in output.glob("*/unit.json"):
            unit = json.loads(path.read_text())["result"]
            name = unit["id"]
            if name in units:
                raise SystemExit(f"duplicate simulation unit: {name}")
            units[name] = unit
            outputs[name] = output
    if not (remotes or local_versions or units):
        raise SystemExit("no ngspice output found")

    return units, outputs, remotes, local_versions, local_models


def record(work, *, local=False, partial=False):
    pdk = find_pdk()
    pins = toolchain.load_pins(SIM)
    if pdk.version != pins["pdk_version"]:
        raise SystemExit(f"expected PDK {pins['pdk_version']}, found {pdk.version}")
    units, outputs, remotes, local_versions, local_models = collect_units(work, pdk, local)
    points, table = {}, []
    planned = {run.name: run for run in runs()}
    planned.update({f"regulation_{case.name}": case for case in regulated.CASES if case.qualification})
    jobs = [(name, run, work, outputs.get(name), units.get(name), pdk, pins["ngspice_min_major"])
            for name, run in planned.items()]
    with ProcessPoolExecutor(6 if local else 2) as pool:
        for name, point, rows in pool.map(score_run, jobs):
            points[name] = point
            table += [(name, *r) for r in rows]

    unscored = {name: point["unscored"] for name, point in points.items() if "unscored" in point}
    if unscored and not partial:
        name = next(iter(unscored))
        raise SystemExit(f"{len(unscored)} of {len(planned)} planned traces are unscored. "
                         f"First: {name} ({unscored[name]}). "
                         "Pass --partial to save a diagnostic record.")
    write_record(pdk.version, points, table, remotes, local_versions, local_models)


def write_record(pdk_version, points, table, remotes, local_versions, local_models):
    git = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True,
                         text=True, check=True).stdout.strip()
    rid = f"{dt.datetime.now(dt.timezone.utc):%Y%m%d-%H%M%S}-{git}"
    inputs = [Path(__file__).resolve(), SIM / "regulated/bench.py", SIM / "topology/sequencing.py",
              SIM / "topology/topology_compare.py", soa.__file__, soa.LIMITS_PATH,
              *sorted((REPO / "design/regulated").glob("*.spice")), REPO / "design/clock/ring-drivers.spice",
              REPO / "layout/mim_parasitics/plate_parasitics.spice"]
    meta = {"record_id": rid, "job_ids": [r["job_id"] for r in remotes], "pdk": pdk_version,
            "runner_klt_version": sorted({str(r.get("runner_klt_version")) for r in remotes}),
            "client_klt_version": sorted({str(r.get("client_klt_version")) for r in remotes}),
            "pdk_stamp_comparison": "match" if remotes else None, "local_klt_version": sorted(local_versions),
            "local_pdk_models_sha256": local_models,
            "coverage": "partial" if any("unscored" in point for point in points.values()) else "complete",
            "screen_v": SCREEN_V,
            "sources_sha256": {str(Path(p).resolve().relative_to(REPO)): regulated.sha(Path(p)) for p in inputs},
            "points": points}
    records = HERE / "records"
    records.mkdir(exist_ok=True)
    with (records / f"{rid}.json").open("x") as f:
        json.dump(meta, f, separators=(",", ":"), allow_nan=False)
    raw = io.StringIO()
    writer = csv.writer(raw, delimiter="\t", lineterminator="\n")
    writer.writerow("run device model check whole_status whole_peak_v whole_time_s "
                    "event_status event_peak_v event_time_s".split())
    for row in table:
        writer.writerow([f"{v:.5g}" if isinstance(v, float) else v for v in row])
    with (records / f"{rid}.tsv.gz").open("xb") as f:
        f.write(gzip.compress(raw.getvalue().encode(), mtime=0))
    with (records / f"{rid}.md").open("x") as f:
        f.write(render(meta))
    print(records / f"{rid}.md")


def render(meta):
    points = meta["points"]
    jobs = ", ".join(f"`{j}`" for j in meta["job_ids"])
    engines = ", ".join(sorted({p["engine_version"] for p in points.values() if "engine_version" in p}))
    local_versions = ", ".join(meta["local_klt_version"])
    scored = sum("unscored" not in p for p in points.values())
    provenance = f"Batch jobs {jobs}" if jobs else "Local klt"
    if not jobs and local_versions:
        provenance += f" {local_versions}"
    lines = [f"# Shutdown and isolation record {meta['record_id']}", "",
             f"{provenance}, ngspice {engines}, PDK {meta['pdk']}. Stimuli are defined in "
             "`sim/isolation/shutdown.py`; the JSON and `.tsv.gz` beside this file hold every value and every "
             f"device peak. Scored {scored} of {len(points)} planned traces.", ""]
    if scored != len(points):
        lines += ["> **Partial record for diagnosis.** The unscored traces leave the planned verification incomplete.", ""]
    lines += ["## Runs", "",
              "| run | FAIL | OPEN | OFF_TEMP | PASS | max MOS abs(VGS) (V, device) | junctions > 0.3 V | out at event / stop (V) |",
              "|---|---:|---:|---:|---:|---|---:|---|"]
    for name, p in points.items():
        if "unscored" in p:
            lines.append(f"| {name} | UNSCORED: {p['unscored']} | | | | | | |")
        elif name.startswith("regulation_"):
            c = p["soa"]["counts"]
            loads = ", ".join(f"{k} {v['vout_mean_v']:.4f} V" for k, v in p["loads"].items())
            lines.append(f"| {name} | {c.get('FAIL', 0)} | {c.get('OPEN', 0)} | {c.get('OFF_TEMPERATURE', 0)} | "
                         f"{c.get('PASS', 0)} | mean VOUT: {loads} | | |")
        else:
            c = p["counts"]
            lines.append(f"| {name} | {c['FAIL']} | {c['OPEN']} | {c['OFF_TEMPERATURE']} | {c['PASS']} | "
                         f"{p['max_hv_vgs'][0]:.3f} {p['max_hv_vgs'][1]} | {len(p['screen'])} | "
                         f"{p['at_event']['out']:.3f} / {p['at_stop']['out']:.3f} |")
    good = {n: p for n, p in points.items() if "unscored" not in p}
    regs = {n: p for n, p in good.items() if n.startswith("regulation_")}
    lines += ["", "## Supply-fall regressions", "",
              "| run | fall starts (us) | max step (ns) | out before fall (V) | clk / clkb before fall (V) |",
              "|---|---:|---:|---:|---|"]
    for name, p in good.items():
        if "fall_us" in p:
            v = p["at_event"]
            lines.append(f"| {name} | {p['event_us']:.5f} | {p['maxstep_ns']:g} | {v['out']:.4f} | "
                         f"{v['clk']:.4f} / {v['clkb']:.4f} |")
    lines += ["", "## #35 sequence: disabled branches", "",
              "EN falls at 76 us. Peak abs current in the original 82-84 us window (nA); the screen is 1 nA "
              "and 1 % of the enabled 10 mA mean.", "",
              "| run | branch | peak 82-84 us (nA) | 1 % of enabled mean (nA) |", "|---|---|---:|---:|"]
    for name, p in regs.items():
        on, off = p["bias"]["enabled"]["branches"], p["bias"]["disabled"]["branches"]
        lines += [f"| {name} | {b} | {v['peak_abs_a'] * 1e9:.4g} | {0.01e9 * abs(on[b]['mean_a']):.4g} |"
                  for b, v in off.items() if b != "vinput"]
    lines += ["", "Screen findings: " + "; ".join(
        f"{n}: {', '.join(p['screen_findings']) or 'none'}" for n, p in regs.items()), "",
        "Settling: peak abs current in each 1 us bin from 76.1 us (nA).", "",
        "| run | branch | " + " | ".join(f"{t}-{t + 1}" for t in range(76, 84)) + " |",
        "|---|---|" + "---:|" * 8]
    for name, p in regs.items():
        lines += [f"| {name} | {b} | " + " | ".join(f"{x * 1e9:.3g}" for x in v) + " |"
                  for b, v in p["settling_peak_a_per_us_from_76"].items()]
    lines += ["", "## FAIL checks", "", "| run | device / check | peak (V) | time (us) |", "|---|---|---:|---:|"]
    for name, p in good.items():
        lines += [f"| {name} | {r['device']} / {r['check']} | {r['peak_v']} | {r.get('time_us', 0):.3f} |"
                  for r in p["fail"]]
    lines += ["", "## Forward-junction screen (exploratory, verdict stays OPEN)", "",
              "Largest value over all scored runs for each device and check above 0.3 V.", "",
              "| device / check | peak (V) | run |", "|---|---:|---|"]
    worst = {}
    for name, p in good.items():
        for r in p.get("screen", []):
            key = f"{r['device']} / {r['check']}"
            if key not in worst or r["whole_v"] > worst[key][0]:
                worst[key] = (r["whole_v"], name)
    lines += [f"| {k} | {v:.3f} | {n} |" for k, (v, n) in sorted(worst.items())]
    lines += ["", "## Restart state", "",
              "Clock resumption requires external EN high, oscillator enable high and a rise on each phase.",
              "",
              "| run | at | vin | out | a | b | vpump | vdd | EN | oscillator EN |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, p in good.items():
        for label in ("at_return", "at_resume"):
            s = p.get(label)
            if s:
                when = "supply/EN return" if label == "at_return" else f"first clock edge {p['clock_resume_us']:.3f} us"
                state = " | ".join(str(s[n]) for n in ("vin", "out", "a", "b", "vpump", "vdd", "enable", "en"))
                lines.append(f"| {name} | {when} | {state} |")
            elif label == "at_resume" and label in p:
                lines.append(f"| {name} | no confirmed clock burst | | | | | | | | |")
    lines += ["", "## Node state at the end of each run", "",
              "| run | vin | out | a | b | vpump | vdd | vhold |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, p in good.items():
        s = p.get("at_stop")
        if s:
            lines.append("| " + " | ".join([name, *(f"{s[n]:.3f}" for n in
                         ("vin", "out", "a", "b", "vpump", "vdd", "vhold"))]) + " |")
    lines += ["", "## Stopped phase, before VIN falls (9.9 us)", "",
              "| run | clk | clkb | vdd | out | a | b |", "|---|---:|---:|---:|---:|---:|---:|"]
    for name, p in good.items():
        s = p.get("stopped_state")
        if s:
            lines.append("| " + " | ".join([name, *(f"{s[n]:.3f}" for n in
                         ("clk", "clkb", "vdd", "out", "a", "b"))]) + " |")
    lines += ["", "## Disconnected feed: VIN after the switch opens (V)", "", "| run | values at +us |", "|---|---|"]
    lines += [f"| {n} | {', '.join(f'{k}: {v}' for k, v in p['vin_of_t'].items())} |"
              for n, p in good.items() if "vin_of_t" in p]
    lines += ["", "## Disabled supply current", "",
              "EN = 0 V, VIN driven, out discharged, no load. EN falls at 8 us; mean current at VIN over 190-200 us.", "",
              "| MOS | VIN (V) | 27 C (uA) | 125 C (uA) | 27 C halves (uA) | 125 C halves (uA) |",
              "|---|---:|---:|---:|---|---|"]
    for mos in ("tt", "ss", "ff"):
        for vin in ("2.97", "3.30", "3.63"):
            cold, hot = (good.get(f"current_noload_{mos}-{t}-{vin}", {}).get("supply") for t in (27, 125))
            if cold and hot:
                halves = lambda s: f"{s['first_half_a'] * 1e6:.4f} / {s['second_half_a'] * 1e6:.4f}"
                lines.append(f"| {mos} | {vin} | {cold['mean_a'] * 1e6:.4f} | {hot['mean_a'] * 1e6:.4f} | "
                             f"{halves(cold)} | {halves(hot)} |")
    lines += ["", "## Discharge", "", "From EN falling at 8 us, 10 nF with 0.05 ohm, threshold 0.1 V.", "",
              "| run | start (V) | time (us) | residual (mV) | window (us) | path peak (mA) | VIN peak in transient (mA) |",
              "|---|---:|---:|---:|---|---:|---:|"]
    for name, p in good.items():
        d = p.get("discharge")
        if d:
            took = "not reached" if d["time_us"] is None else f"{d['time_us']:.3f}"
            lines.append(f"| {name} | {d['start_v']:.3f} | {took} | {d['residual_peak_v'] * 1e3:.3f} | "
                         f"{d['residual_window_us'][0]:g}-{d['residual_window_us'][1]:g} | "
                         f"{d['path_peak_a'] * 1e3:.2f} | {d['transient_supply_peak_a'] * 1e3:.2f} |")
    lines += ["", "## Isolation leakage", "",
              "Positive terminal current enters the receiving clamp. Settling compares the terminal current range "
              "over the last two windows with the larger of 5 nA and 2% of the final mean.", "",
              "| run | direction | out (V) | vin (V) | window (us) | terminal (uA) | isolator (uA) | "
              "discharge (uA) | COUT (uA) | feedback (uA) | internal residual (uA) | settled |",
              "|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|"]
    for name, p in good.items():
        leak = p.get("leak")
        if not leak:
            continue
        for item in leak["windows"]:
            lo, hi = item["window_us"]
            optional = " | ".join(f"{item[key] * 1e6:.4f}" if key in item else "" for key in
                                  ("cap_mean_a", "feedback_mean_a", "internal_residual_a"))
            settled = ("yes" if leak["settled"] else "no") if item is leak["windows"][-1] else ""
            lines.append(f"| {name} | {leak['direction']} | {leak['bias']['out']:.3f} | {leak['bias']['vin']:.3f} | "
                         f"{lo:g}-{hi:g} | {item['mean_a'] * 1e6:.4f} | {item['isolation_mean_a'] * 1e6:.4f} | "
                         f"{item['discharge_mean_a'] * 1e6:.4f} | {optional} | {settled} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build or record the shutdown and isolation study.")
    commands = parser.add_subparsers(dest="command", required=True)
    build_command = commands.add_parser("build", help="generate decks and batch requests")
    record_command = commands.add_parser("record", help="verify, score and publish the traces")
    for command in (build_command, record_command):
        command.add_argument("workdir", type=Path)
        command.add_argument("--local", action="store_true", help="use the local replay workflow")
    record_command.add_argument("--partial", action="store_true", help="allow an incomplete diagnostic record")
    args = parser.parse_args()
    workdir = args.workdir.resolve()
    if args.command == "build":
        build(workdir, local=args.local)
    else:
        record(workdir, local=args.local, partial=args.partial)

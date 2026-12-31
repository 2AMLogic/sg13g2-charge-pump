"""Shutdown, isolation and restart study of the protected doubler (issue #36).

    python3 sim/isolation/shutdown.py build <workdir>      # decks + klt sim request
    for j in faults long current; do       # one batch job each
      klt sim <workdir>/request-$j.json -o <workdir>/out-$j --wait-for-capacity 600 --report-out <workdir>/out-$j/report.json
    done
    python3 sim/isolation/shutdown.py record <workdir>     # score and write a record

The circuit is design/regulated/doubler.spice with its real drivers. Every
transient is scored by sim/harness/soa.py over the whole trace and again from
the event edge.
"""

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
from harness import soa, toolchain  # noqa: E402
from harness.pdk import find_pdk  # noqa: E402

US = 1e-6
EVENT_US = 8.0          # the pump has reached its output before every event
LOAD_US = 6.0           # 10 mA applied this early in the loaded variants
SCREEN_V = 0.3          # DR-0002 proposal; exploratory, not a bound
DISCHARGED_V = 0.1      # proposed discharge threshold
FALL_US = 0.01          # 10 ns supply and enable falls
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
KEY_NODES = ("vin", "enable", "out", "a", "b", "vpump", "vdd", "clk", "clkb", "vhold", "dg", "uvok", "gi", "ng", "drive")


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
                "current": 200, "vin_disc": 40, "disc_restart": 55, "early_fall": 10, "leak_in_out": 30, "leak_out_in": 30, "held_out_cold": 12}.get(self.case, 14)

    @property
    def event_us(self):
        if self.case == "early_fall":
            return EARLY_US
        return 0.0 if self.case in ("fast_ramp", "held_out_cold") else EVENT_US

    @property
    def maxstep_ns(self):
        # The clock is stopped for nearly all of a current run.
        return 2.0 if self.case == "current" else 0.5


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
        yield Run("leak_in_out", corner)
        yield Run("leak_out_in", corner)
    # Not a required case: it bounds what the block does not cover.
    yield Run("held_out_cold", "tt27")


def pwl(*points):
    return "pwl(" + " ".join(f"{t:g}u {v:g}" if t else f"0 {v:g}" for t, v in points) + ")"


def supplies(run):
    """(VIN points, EN points) in microseconds and volts."""
    vin, e, f = run.pvt[3], EVENT_US, FALL_US
    up = [(0, 0), (0.25, vin)]
    on = [(0, 0), (0.30, 0), (0.35, 2.5)]
    off = [(e, 2.5), (e + f, 0)]
    cut = [(e, vin), (e + f, 0)]
    again = [(e + 0.05, 0), (e + 0.25, vin)]
    case = run.case
    if case in ("disable", "current", "leak_in_out"):
        return up, on + off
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
    vin = run.pvt[3]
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
        "Rout out capout 0.05",
        "Cout capout 0 10n",
        "* The load sink stops drawing below 1 V so it cannot drive out negative.",
        "Vload out load 0",
        f"Vilim ilim 0 {load}",
        "Bload load 0 I=v(ilim)*min(max(v(load),0),1)",
    ]
    if run.case in ("leak_in_out", "leak_out_in", "held_out_cold"):
        level, at = {"leak_in_out": (0, 16), "leak_out_in": (5.0, 7.9), "held_out_cold": (5.0, 1)}[run.case]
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
    nodes = sorted(set(soa.nodes(devices)) | set(KEY_NODES))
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
    vectors = " ".join([*(f"v({n})" for n in nodes), *(f"i({p})" for p in PROBES)])
    # The plate-parasitic include is already inlined by read_fragment.
    lines += [f".temp {temp}", # Default reltol aborts ("timestep too small") on stopped-clock decks.
              ".options method=gear maxord=2 itl4=100 reltol=3e-4", text, ".control",
              *[f"pre_osdi {rel(p)}" for p in pdk.osdi_files], "set numdgt=7", "set wr_singlescale",
              "set wr_vecnames", "set noaskquit", f"save {vectors}",
              f"tran 0.5n {run.stop_us}u 0 {run.maxstep_ns:g}n", f"wrdata wave.dat {vectors}", ".endc", ".end", ""]
    return "\n".join(lines)


def regulation_deck(pdk, case):
    """The #35 qualification sequence with the isolator in the path."""
    text = regulated.deck(case, pdk, 0.5)[0]
    text = text.replace(str(pdk.path), f"$PDK_ROOT/{pdk.variant}").replace('"', "")
    return text.replace("set numdgt=12", "set numdgt=8")


def build(work):
    pdk = find_pdk()
    pin = toolchain.load_pins(SIM)["pdk_version"]
    if pdk.version != pin:
        raise SystemExit(f"batch decks require PDK {pin}, found {pdk.version}")
    work.mkdir(parents=True)
    decks = {run.name: deck(pdk, run) for run in runs()}
    decks.update({f"regulation_{c.name}": regulation_deck(pdk, c)
                  for c in regulated.CASES if c.qualification})
    for name, text in decks.items():
        (work / f"{name}.cir").write_text(text)
    # Separate jobs keep each one inside the batch job timeout.
    for job, names in batches(decks).items():
        units = [{"id": n, "deck": f"{n}.cir", "outputs": ["wave.dat"], "timeout_s": 3400} for n in names]
        request = {"backend": "batch", "models": {"pdk": pdk.variant}, "decks": units,
                   "options": {"max_workers": 8, "ngspice_init": ["set num_threads=1"]},
                   "batch": {"job_timeout_s": 3600}}
        (work / f"request-{job}.json").write_text(json.dumps(request, indent=1))
        print(f"{job}: {len(units)} decks")


def batches(decks):
    jobs = {"faults": [], "long": [], "current": []}
    for name in decks:
        key = "current" if name.startswith(("current", "disc_restart")) else (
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


def stress(devices, time, waves, run):
    _, _, temp, _ = run.pvt
    args = dict(corner=run.corner, temp_c=temp)
    whole = soa.score(devices, time, waves, stop_time_s=run.stop_us * US, **args)
    start = run.event_us * US
    i = bisect.bisect_left(time, start)
    # The event window starts at the last sample before the edge.
    i = max(i - 1, 0)
    event = soa.score(devices, [t - time[i] for t in time[i:]], {n: v[i:] for n, v in waves.items()},
                      stop_time_s=run.stop_us * US - time[i], **args) if i else whole
    rows = []
    for w, e in zip(whole.results, event.results, strict=True):
        rows.append((w.device, w.model, w.check, w.status, w.peak_v, w.time_s,
                     e.status, e.peak_v, e.time_s + time[i]))
    return rows


def clock_resume(time, waves, after):
    """First rising crossing of half the clock rail by either phase after `after`."""
    i = bisect.bisect_left(time, after)
    prev = {n: waves[n][i] > waves["vdd"][i] / 2 for n in ("clk", "clkb")}
    for k in range(i + 1, len(time)):
        for n in prev:
            now = waves[n][k] > max(waves["vdd"][k] / 2, 0.5)
            if now and not prev[n]:
                return time[k]
            prev[n] = now
    return None


def measure(run, time, waves, devices):
    rows = stress(devices, time, waves, run)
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
        lo, hi = 25 * US, stop
        k, m = span(time, lo, hi)
        leak = {"window_us": [25, run.stop_us],
                "bias": {"out": at(time, waves["out"], stop), "vin": at(time, waves["vin"], stop)},
                "discharge_mean_a": mean(time, waves["vdis"], lo, hi)}
        if run.case == "leak_out_in":
            # out is held at 5 V; current pushed back into the grounded VIN source.
            values = waves["vinput"]
            leak["direction"] = "out->in"
        else:
            # out is held at 0 V; current through the series isolator probe.
            values = waves["viso"]
            leak["direction"] = "in->out"
        leak.update(mean_a=mean(time, values, lo, hi), peak_abs_a=max(map(abs, values[k:m])))
        point["leak"] = leak
    return point, rows


def score_run(job):
    """Score one waveform; runs in a worker process."""
    run, wave, engine, deck_path = job
    try:
        _, devices, nodes = plan(run)
        time, waves = regulated.read_wave(wave, nodes, PROBES)
        point, rows = measure(run, time, waves, devices)
    except (ValueError, OSError, soa.SoaError) as exc:
        return run.name, {"case": run.case, "corner": run.corner, "load": run.load, "unscored": str(exc)}, []
    point.update(deck_sha256=regulated.sha(Path(deck_path)), wave_sha256=regulated.sha(wave), engine_version=engine)
    return run.name, point, rows


def regulation_point(case, work, wave):
    pdk = find_pdk()
    _, devices, nodes, probes = regulated.deck(case, pdk, 0.5)
    time, waves = regulated.read_wave(wave, nodes, probes)
    point, report = regulated.measure(case, time, waves, devices)
    point["screen_findings"] = regulated.screen(point, case)
    names = [n for n in point["bias"]["disabled"]["branches"] if n != "vinput"]
    settle = {}
    for n in (n for n in names if n in waves):
        settle[n] = []
        for lo in range(76, 84):
            i, j = span(time, (lo + (0.1 if lo == 76 else 0)) * US, (lo + 1) * US)
            settle[n].append(max(map(abs, waves[n][i:j])))
    point["settling_peak_a_per_us_from_76"] = settle
    point["fail"] = [{"device": r.device, "check": r.check, "peak_v": round(r.peak_v, 3)}
                     for r in report.results if r.status == soa.FAIL]
    return point


def record(work):
    pdk = find_pdk()
    pin = toolchain.load_pins(SIM)["pdk_version"]
    # One report per batch job, in out-<job>/report.json.
    remotes, units, outputs = [], {}, {}
    for path in sorted(work.glob("out-*/report.json")):
        report = json.loads(path.read_text())
        env = report.get("environment", {})
        remote = env.get("remote") or {}
        if not remote.get("job_id") or env.get("engine") != "ngspice":
            raise SystemExit(f"{path.parent.name}: a batch ngspice job identity is required to create a record")
        stamp = ((remote.get("worker_environment") or {}).get("pdk_stamp_comparison") or {}).get("status")
        if pdk.version != pin or stamp != "match":
            raise SystemExit(f"PDK not verified against the pin: client {pdk.version}, worker stamp {stamp}")
        remotes.append(remote)
        for unit in report.get("units", []):
            units[unit["id"]] = unit
            outputs[unit["id"]] = path.parent
    if not remotes:
        raise SystemExit("no batch report found")

    def wave_of(name, text):
        unit = units.get(name)
        if not unit or unit.get("status") != "pass":
            raise ValueError(f"batch unit {unit.get('status') if unit else 'missing'}")
        if (work / f"{name}.cir").read_text() != text:
            raise ValueError("saved deck differs from the planned deck")
        found = list(outputs[name].glob(f"**/{name}/wave.dat"))
        if len(found) != 1:
            raise ValueError(f"expected one waveform, found {len(found)}")
        return found[0], unit

    points, table, jobs = {}, [], []
    for run in runs():
        try:
            text = deck(pdk, run)
            wave, unit = wave_of(run.name, text)
            jobs.append((run, wave, unit.get("engine_version"), str(work / f"{run.name}.cir")))
            points[run.name] = None  # keep the run order
        except (ValueError, OSError) as exc:
            points[run.name] = {"case": run.case, "corner": run.corner, "load": run.load,
                                "unscored": str(exc).replace(str(work), "<workdir>")}
    with ProcessPoolExecutor(2) as pool:
        for name, point, rows in pool.map(score_run, jobs):
            points[name] = point
            table += [(name, *r) for r in rows]
    for case in (c for c in regulated.CASES if c.qualification):
        name = f"regulation_{case.name}"
        try:
            wave, unit = wave_of(name, regulation_deck(pdk, case))
            points[name] = regulation_point(case, work, wave)
            points[name].update(wave_sha256=regulated.sha(wave), engine_version=unit.get("engine_version"))
        except (ValueError, OSError, soa.SoaError) as exc:
            points[name] = {"unscored": str(exc).replace(str(work), "<workdir>")}

    git = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True,
                         text=True, check=True).stdout.strip()
    rid = f"{dt.datetime.now(dt.timezone.utc):%Y%m%d-%H%M%S}-{git}"
    inputs = [Path(__file__).resolve(), SIM / "regulated/bench.py", soa.__file__, soa.LIMITS_PATH,
              *sorted((REPO / "design/regulated").glob("*.spice")), REPO / "design/clock/ring-drivers.spice",
              REPO / "layout/mim_parasitics/plate_parasitics.spice"]
    meta = {"record_id": rid, "job_ids": [r["job_id"] for r in remotes], "pdk": pdk.version,
            "runner_klt_version": sorted({str(r.get("runner_klt_version")) for r in remotes}),
            "client_klt_version": sorted({str(r.get("client_klt_version")) for r in remotes}),
            "pdk_stamp_comparison": "match", "screen_v": SCREEN_V,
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
    lines = [f"# Shutdown and isolation record {meta['record_id']}", "",
             f"Batch jobs {', '.join(f'`{j}`' for j in meta['job_ids'])}, PDK {meta['pdk']}. Stimuli are defined in "
             "`sim/isolation/shutdown.py`; the JSON and `.tsv.gz` beside this file hold every value and every "
             "device peak.", "",
             "## Runs", "",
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
              "Largest value over all fault runs for each device and check above 0.3 V.", "",
              "| device / check | peak (V) | run |", "|---|---:|---|"]
    worst = {}
    for name, p in good.items():
        for r in p.get("screen", []):
            key = f"{r['device']} / {r['check']}"
            if key not in worst or r["whole_v"] > worst[key][0]:
                worst[key] = (r["whole_v"], name)
    lines += [f"| {k} | {v:.3f} | {n} |" for k, (v, n) in sorted(worst.items())]
    lines += ["", "## Restart state", "",
              "| run | at | vin | out | a | b | vpump |", "|---|---|---:|---:|---:|---:|---:|"]
    for name, p in good.items():
        for label in ("at_return", "at_resume"):
            s = p.get(label)
            if s:
                when = "supply/EN return" if label == "at_return" else f"first clock edge {p['clock_resume_us']:.3f} us"
                lines.append(f"| {name} | {when} | {s['vin']} | {s['out']} | {s['a']} | {s['b']} | {s['vpump']} |")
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
              "| run | direction | out (V) | vin (V) | leakage (uA) | discharge path (uA) | window (us) |",
              "|---|---|---:|---:|---:|---:|---|"]
    for name, p in good.items():
        k = p.get("leak")
        if k:
            amps = k["mean_a"]
            lines.append(f"| {name} | {k['direction']} | {k['bias']['out']:.3f} | {k['bias']['vin']:.3f} | "
                         f"{amps * 1e6:.4f} | {k['discharge_mean_a'] * 1e6:.4f} | {k['window_us'][0]}-{k['window_us'][1]} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    command, workdir = sys.argv[1], Path(sys.argv[2]).resolve()
    {"build": build, "record": record}[command](workdir)

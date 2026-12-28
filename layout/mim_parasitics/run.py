#!/usr/bin/env python3
"""Characterize one cap_cmim unit's plate parasitics into a new record directory.

    python3 layout/mim_parasitics/run.py \
        --klt "uvx --from git+https://github.com/2AMLogic/klayout-tools@<pin> klt"

Records are append-only: an existing record directory is never written to.
"""

from __future__ import annotations

import argparse
import collections
import datetime
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "layout"))
sys.path.insert(0, str(ROOT / "sim"))

import toolchain_pin  # noqa: E402
from harness import pdk as harness_pdk  # noqa: E402

SOURCE = HERE / "plate_parasitics.spice"
# rule categories a complete native run reports on the pinned PDK
NATIVE_RULES = HERE / "inputs" / "native_drc_rules.json"
CASES = ("bare", "under_route")
KLAYOUT_PY = "klayout==0.30.12"
CDEV_F = 3.758e-12  # cap_typ 50x50 um; checked against extraction and ngspice
# deck coefficients (decks/sg13g2_parasitics.py), used only for the hand estimate
TM1_AREA_FF, TM1_PERIM_FF = 0.005649, 0.037383


def run_status(cmd, cwd=None, ok=(0,)):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=900)
    if proc.returncode not in ok:
        raise RuntimeError(f"{shlex.join(map(str, cmd))}: exit {proc.returncode}\n"
                           f"{proc.stdout[-3000:]}\n{proc.stderr[-3000:]}")
    return proc.returncode, proc.stdout + proc.stderr


def run(cmd, cwd=None, ok=(0,)):
    return run_status(cmd, cwd, ok)[1]


def parse_netlist(text: str) -> dict:
    """Capacitances (fF) from a klt-extracted netlist, keyed by net pair."""
    caps: dict = {}
    devices = []
    for line in text.splitlines():
        parts = line.split()
        if not parts or not parts[0].startswith("C"):
            continue
        a, b = (re.sub(r"__(par|t\d+)$", "", n) for n in parts[1:3])
        value = float(parts[3]) * 1e15
        if parts[0].startswith("C$"):
            devices.append((a, b, value))
        else:
            caps["-".join(sorted((a, b)))] = caps.get("-".join(sorted((a, b))), 0.0) + value
    if len(devices) != 1 or devices[0][:2] != ("MINUS", "PLUS"):
        raise RuntimeError(f"expected exactly one MINUS/PLUS device capacitor, got {devices}")
    return {"device_ff": devices[0][2], "caps_ff": caps}


def check_native_run(returncode: int, output: str, rules: list, violations: dict, expected: list):
    """Reject a native DRC run that did not execute every rule.

    The PDK runner only logs a failed table worker, then merges the surviving
    tables and can exit 0, so an empty violation map alone proves nothing.
    """
    failed = re.findall(r"^.*(?:generated an exception|Traceback \(most recent call last\)).*$",
                        output, re.MULTILINE)
    if failed:
        raise RuntimeError(f"native DRC worker failed: {failed[:5]}\n{output[-3000:]}")
    missing = collections.Counter(expected) - collections.Counter(rules)
    extra = collections.Counter(rules) - collections.Counter(expected)
    if missing or extra:
        raise RuntimeError(f"native DRC coverage differs from {NATIVE_RULES.name}: "
                           f"missing {sorted(missing)[:20]}, unexpected {sorted(extra)[:20]}")
    if returncode == 1 and not violations:
        raise RuntimeError(f"native DRC exit 1 with no violations:\n{output[-3000:]}")


def executable_version(output: str) -> str:
    """Version of the `klayout` binary the PDK runner found on PATH, as it logged it.

    This is the engine that executes the rules. KLAYOUT_PY only runs the driver.
    """
    found = set(re.findall(r"KLayout version detected: (\S+)", output))
    if len(found) != 1:
        raise RuntimeError(f"native DRC logged no single KLayout version: {sorted(found)}\n"
                           f"{output[-3000:]}")
    return found.pop()


def native_drc(pdk_dir: Path, gds: Path, top: str, work: Path, out: Path, table=None) -> dict:
    deck = pdk_dir / "libs.tech/klayout/tech/drc/run_drc.py"
    cmd = ["uv", "run", "--no-project", "--with", KLAYOUT_PY, "python", "-I", str(deck),
           f"--path={gds}", f"--topcell={top}", f"--run_dir={work}",
           "--run_mode=flat", "--no_density", "--mp=2"]
    if table:
        cmd.append(f"--table={table}")
    returncode, output = run_status(cmd, ok=(0, 1))
    dbs = sorted(work.glob("*.lyrdb"))
    if not dbs:
        raise RuntimeError(f"native DRC wrote no result database in {work}")
    rules, violations = [], {}
    for db in dbs:
        tree = ET.parse(db).getroot()
        rules += [c.findtext("name") for c in tree.find("categories")]
        for item in tree.find("items"):
            name = item.findtext("category").strip("'")
            violations[name] = violations.get(name, 0) + 1
    expected = json.loads(NATIVE_RULES.read_text())[table or "full"]
    check_native_run(returncode, output, rules, violations, expected)
    home = str(Path.home())
    for i, db in enumerate(dbs):
        name = out.name if i == 0 else f"{i}-{out.name}"
        (out.parent / name).write_text(db.read_text().replace(str(work), ".").replace(home, "~"))
    return {"klayout_executable": executable_version(output), "rules_in_database": len(rules), "mim_rules": sorted(r for r in rules if r.startswith("MIM")),
            "violations": violations}


def ngspice(deck: str, work: Path, name: str) -> str:
    (work / f"{name}.spice").write_text(deck)
    return run(["ngspice", "-b", f"{name}.spice"], cwd=work)


def values(log: str, name: str) -> list[float]:
    found = re.findall(rf"^{name} = (\S+)", log, re.MULTILINE)
    if not found:
        raise RuntimeError(f"ngspice printed no {name}:\n{log[-2000:]}")
    return [float(v) for v in found]


def check_superposition(points: list, tol: float = 1e-5):
    """Signed transfer terms must add: both plates driven = bottom only + top only."""
    for p in points:
        if not math.isclose(p["cbot_ff"] + p["ctop_ff"], p["cboth_ff"], rel_tol=tol):
            raise RuntimeError(f"RF transfer terms do not add at {p['hz']:g} Hz: {p}")


def selected_values(path: Path) -> dict:
    return {k: float(v) for k, v in re.findall(
        r"^\.param (mim_cpar_(?:bot|top)_ratio) = (\S+)", path.read_text(), re.MULTILINE)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--klt", default="klt")
    ap.add_argument("--records", type=Path, default=HERE / "records")
    args = ap.parse_args()
    klt = shlex.split(args.klt)
    klt_version = toolchain_pin.check(klt)
    found = harness_pdk.find_pdk(ROOT / "sim")
    pdk_dir = found.path
    pdk_version = (pdk_dir / ".fetched-version").read_text().strip()
    wanted = json.loads((ROOT / "sim/toolchain.json").read_text())["pdk_version"]
    if pdk_version != wanted:
        raise RuntimeError(f"PDK {pdk_version} != pinned {wanted}")

    now = datetime.datetime.now(datetime.timezone.utc)
    sha = run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"]).strip()
    dirty = bool(run(["git", "-C", str(ROOT), "status", "--porcelain", "--",
                      "layout/mim_parasitics/run.py", "layout/mim_parasitics/inputs",
                      "layout/mim_parasitics/decks"]).strip())
    rid = f"{now:%Y%m%d-%H%M%S}-{sha}"
    rec = args.records.resolve() / rid
    rec.mkdir(parents=True, exist_ok=False)
    data = {"record": rid, "runner_commit": sha, "runner_inputs_dirty": dirty,
            "klt": klt_version, "klt_command": args.klt, "pdk": f"IHP-Open-PDK {pdk_version}",
            "ngspice": run(["ngspice", "--version"]).split("\n")[1].strip("* "),
            "native_drc_klayout_python": KLAYOUT_PY, "commands": [], "cases": {}}

    def call(*a, ok=(0,)):
        data["commands"].append("klt " + shlex.join(a))
        return run([*klt, *a], cwd=rec, ok=ok)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for case in (*CASES, "negative_mim_c"):
            shutil.copy(HERE / "inputs" / f"{case}.json", rec / f"{case}.json")
            top = f"mim_{case}"
            call("draw", "--params", f"{case}.json", "--cell-name", top, "-o", f"{case}.gds")
        neg = native_drc(pdk_dir, rec / "negative_mim_c.gds", "mim_negative_mim_c",
                         tmp / "neg", rec / "negative_mim_c.native.lyrdb", table="mim")
        if not neg["violations"].get("MIM.c"):
            raise RuntimeError(f"negative control did not fire MIM.c: {neg}")
        data["negative_control"] = neg
        data["native_drc_klayout_executable"] = neg["klayout_executable"]

        for case in CASES:
            call("drc", f"{case}.gds", "--deck", "sg13g2", "--portable-paths",
                 "--format", "json", "-o", f"{case}.drc.json")
            curated = json.loads((rec / f"{case}.drc.json").read_text())
            native = native_drc(pdk_dir, rec / f"{case}.gds", f"mim_{case}", tmp / case,
                                rec / f"{case}.native.lyrdb")
            if native["klayout_executable"] != neg["klayout_executable"]:
                raise RuntimeError(f"{case}: KLayout binary changed during the run: "
                                   f"{neg['klayout_executable']} -> {native['klayout_executable']}")
            if curated["status"] != "clean" or native["violations"]:
                raise RuntimeError(f"{case}: DRC not clean: {curated['status']} {native['violations']}")
            report = call("extract", f"{case}.gds", "--deck", "sg13g2", "--parasitics",
                          "--top-cell-pins", "-o", f"{case}.extracted.spice", "--format", "json")
            report = report[report.index("{"):].replace(str(Path.home()), "~")
            (rec / f"{case}.extract.json").write_text(report)
            ex = json.loads(report)
            if ex["device_counts"] != {"cap_cmim": 1}:
                raise RuntimeError(f"{case}: devices {ex['device_counts']}")
            if ex["parasitics"]["unmodelled_overlaps"]:
                raise RuntimeError(f"{case}: unmodelled overlaps reported")
            parsed = parse_netlist((rec / f"{case}.extracted.spice").read_text())
            data["cases"][case] = {**parsed, "curated_drc": curated["status"], "native_drc": native,
                                   "provenance": ex["provenance"]}
            data["curated_drc_unenforced_rules"] = len(curated["coverage"]["unmodeled_rules"])

        lib = (HERE / "decks/rfcmim_compare.spice").read_text()
        rf = {}
        for corner in ("cap_typ", "cap_bcs", "cap_wcs"):
            log = ngspice(lib.replace("@PDK@", str(pdk_dir)).replace("@CORNER@", corner), tmp, corner)
            freqs = [1e6, 1e8, 1e9]
            cols = {k: values(log, k) for k in ("cbot", "ctop", "cboth", "cdev")}
            rf[corner] = [{"hz": f, **{f"{k}_ff": v[i] * 1e15 for k, v in cols.items()}}
                          for i, f in enumerate(freqs)]
            check_superposition(rf[corner])
            (rec / f"rfcmim.{corner}.log").write_text(log.replace(str(pdk_dir), "$PDK_PATH"))
        data["rfcmim"] = rf

        ratios = {
            "bot": {c: (d["caps_ff"]["MINUS-vsubs"] + d["caps_ff"].get("MINUS-ROUTE", 0.0))
                    / d["device_ff"] for c, d in data["cases"].items()},
            "top": {c: d["caps_ff"]["PLUS-vsubs"] / d["device_ff"] for c, d in data["cases"].items()},
        }
        data["ratios_others_ac_ground"] = ratios

        # hand estimate (not an extraction): top feed metal beyond the bottom plate
        length, width = 60.6 - 50.6, 5.0
        data["top_feed_only_estimate_ff"] = length * width * TM1_AREA_FF + (2 * length + width) * TM1_PERIM_FF

        sel = selected_values(SOURCE)
        for plate, key in (("bot", "mim_cpar_bot_ratio"), ("top", "mim_cpar_top_ratio")):
            if not math.isclose(sel[key], ratios[plate]["under_route"], rel_tol=1e-4):
                raise RuntimeError(f"{SOURCE.name} {key}={sel[key]} != extracted {ratios[plate]['under_route']}")
        demo = (HERE / "decks/demo.spice").read_text()
        log = ngspice(demo.replace("@PDK@", str(pdk_dir)).replace("@SOURCE@", str(SOURCE)), tmp, "demo")
        got = {k: values(log, k)[0] for k in ("bare_dev", "bare_extra", "cbot", "ctop")}
        for k, plate in (("cbot", "bot"), ("ctop", "top")):
            want = sel[f"mim_cpar_{plate}_ratio"] * CDEV_F
            if not math.isclose(got[k], want, rel_tol=1e-3):
                raise RuntimeError(f"demo {k}={got[k]} want {want}")
        if abs(got["bare_extra"]) > 1e-18 or not math.isclose(got["bare_dev"], CDEV_F, rel_tol=1e-3):
            raise RuntimeError(f"demo bare instance: {got}")
        data["demo"] = {k: v * 1e15 for k, v in got.items()}
        (rec / "demo.log").write_text(log.replace(str(pdk_dir), "$PDK_PATH").replace(str(ROOT), "."))

    (rec / "record.json").write_text(json.dumps(data, indent=2).replace(str(Path.home()), "~") + "\n")
    leaks = [p.name for p in rec.iterdir() if p.suffix != ".gds" and str(Path.home()) in p.read_text()]
    if leaks:
        raise RuntimeError(f"home paths in {leaks}")
    print(rec)
    return 0


if __name__ == "__main__":
    sys.exit(main())

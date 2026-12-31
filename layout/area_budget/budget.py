"""Schematic-stage macro area planning estimate for target-spec row 10 (DR-0003).

    python3 layout/area_budget/budget.py

Device quantities of the integrated pump are read from its netlist. The
isolation and discharge quantities are transcribed from the unmerged issue #36
revision. Every footprint factor below is an assumption, not a measurement.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sim"))
from harness.fragments import read_fragment  # noqa: E402

NETLIST = ROOT / "design/regulated/doubler.spice"
PLANNING_MM2 = 2.0  # planning figure, not a pass/fail bound

# MiM unit pitch: plate + 2 x 0.6 um Metal5 enclosure (MIM.c) + spacing and feeds.
PITCH_UM = {50.0: 54.0, 20.0: 24.0}
# MOS active area per um of width: W * (L + 0.16 contact + 2 x 0.11 Cnt.f).
SD_UM = 0.38
# Multiplier on active area for gate contacts, straps, ties, wells and guard rings.
LARGE_W_UM, LARGE_FACTOR, SMALL_FACTOR = 500.0, 3.0, 8.0
# High-ohmic poly resistor: model-file rsh, drawn width and line pitch.
RSH_OHM, R_WIDTH_UM, R_PITCH_UM = 1360.0, 1.0, 2.0
INTERFACE_UM2 = 5000.0   # EN and REF entry, protection and test access
SHARED = 0.15            # inter-block routing, supply straps, outer guard ring

# Issue #36 at d896824: design/regulated/protection.spice.
# MOS as (name, total width um, L um); MiM as 50 um units; resistors in ohm.
ISOLATION_MOS = [
    ("XMiso", 10000, .5), ("XMoff", 6500, .5), ("XMoff2", 20, .5), ("XDhold", 200, .5),
    ("XUload/XUmir", 16, 1), ("XUsense/XUref", 40, 1), ("XUfoot", 12, .6),
    ("XNonEn/XNonVin", 40, .6), ("XNdisEn/XNdisVin/XUinv/XNng/XNngEn", 50, .6),
    ("XReset2", 8, .6), ("XMdis", 80, .6),
]
ISOLATION_MIM_UNITS = 15 + 5 + 15 + 100
ISOLATION_OHM = (500e3 + 220e3 + 1.1e6 + .9e6 + 15e3 + 100e3 + 400e3
                 + 2.4e6 + 7.2e6 + 2.4e6 + 1e6 + 6e6 + 1e6 + 6e6 + 6e6 + 1e6)

_SCALE = {"": 1, "k": 1e3, "meg": 1e6, "u": 1}  # "u": lengths stay in um


def _number(text):
    value, suffix = re.fullmatch(r"([\d.]+)(meg|k|u)?", text).groups()
    return float(value) * _SCALE[suffix or ""]


def netlist_quantities(text):
    """Flatten the design cards into MOS, MiM, poly-resistor and ideal-R lists."""
    subckts, top, block = {}, [], None
    for line in text.lower().splitlines():
        words = line.split()
        if not words or words[0].startswith("*"):
            continue
        if words[0] == ".subckt":
            block = subckts[words[1]] = []
        elif words[0] == ".ends":
            block = None
        else:
            (top if block is None else block).append(words)
    mos, mim, poly, ohms = [], [], [], []

    def walk(cards, prefix, k):
        for words in cards:
            name = prefix + words[0]
            args = dict(w.split("=") for w in words if "=" in w)
            head = [w for w in words if "=" not in w]
            if name.rsplit(".", 1)[-1].startswith("r"):
                ohms.append((name, _number(words[3])))
                continue
            if not name.rsplit(".", 1)[-1].startswith("x"):
                continue  # sources and probes occupy no area
            model = head[-1]
            m = k if args.get("m") == "{k}" else int(args.get("m", 1))
            if model in ("sg13_hv_nmos", "sg13_hv_pmos"):
                mos.append((name, _number(args["w"]) * m, _number(args["l"])))
            elif model == "cap_cmim":
                mim.append((name, _number(args["w"]), _number(args["l"]), m))
            elif model == "rhigh":
                poly.append((name, _number(args["w"]), _number(args["l"])))
            elif model in subckts:
                walk(subckts[model], name + ".", int(args.get("k", 1)))
            elif model != "mim_plate_par":  # parasitic of an existing plate
                raise ValueError(f"{name}: unbudgeted model {model}")

    walk(top, "", 1)
    return mos, mim, poly, ohms


def mos_um2(devices):
    return sum(w * (l + SD_UM) * (LARGE_FACTOR if w >= LARGE_W_UM else SMALL_FACTOR)
               for _, w, l in devices)


def resistor_um2(ohm):
    return ohm / RSH_OHM * R_WIDTH_UM * R_PITCH_UM


def budget(text=None):
    """Component name -> footprint in um^2, before the shared allowance."""
    mos, mim, poly, ohms = netlist_quantities(
        read_fragment(NETLIST) if text is None else text)
    unbudgeted = {n for n, *_ in mim}

    def bank(names):
        picked = [c for c in mim if c[0] in names]
        unbudgeted.difference_update(c[0] for c in picked)
        return sum(m * PITCH_UM[w] ** 2 for _, w, _, m in picked)

    drivers = tuple(f"x{p}{i}." for p in "ab" for i in range(1, 7))
    switches = ("xmn", "xmp")
    rail = ("xpass",)
    parts = {
        "flying banks (200 units)": bank(("xc1", "xc2")),
        "clock-rail decoupling (133 units)": bank(("xcrail",)),
        "oscillator capacitors (5)": bank(("xcr1", "xcr2", "xcr3", "xcr4", "xcr5")),
        "pump switches": mos_um2([d for d in mos if d[0].startswith(switches)]),
        "clock-rail pass device": mos_um2([d for d in mos if d[0].startswith(rail)]),
        "clock drivers": mos_um2([d for d in mos if d[0].startswith(drivers)]),
        "oscillator, control, reference input": mos_um2(
            [d for d in mos if not d[0].startswith(switches + rail + drivers)]),
        "divider and bias resistors": (sum(w * l * R_PITCH_UM / R_WIDTH_UM for _, w, l in poly)
                                       + resistor_um2(sum(v for _, v in ohms))),
        "isolation/discharge MiM (135 units)": ISOLATION_MIM_UNITS * PITCH_UM[50.0] ** 2,
        "isolation/discharge MOS": mos_um2(ISOLATION_MOS),
        "isolation/discharge resistors": resistor_um2(ISOLATION_OHM),
        "interface allowance": INTERFACE_UM2,
    }
    if unbudgeted:
        raise ValueError(f"capacitors in no footprint subtotal: {sorted(unbudgeted)}")
    return parts


def plate_area_um2():
    """Drawn MiM plate area, for the PDK's MIM.gR recommendation."""
    mim = netlist_quantities(read_fragment(NETLIST))[1]
    return sum(w * l * m for _, w, l, m in mim) + ISOLATION_MIM_UNITS * 2500


def main():
    parts = budget()
    subtotal = sum(parts.values())
    total = subtotal * (1 + SHARED)
    for name, area in parts.items():
        print(f"{name:40s} {area / 1e6:8.4f} mm2")
    print(f"{'subtotal':40s} {subtotal / 1e6:8.4f} mm2")
    print(f"{f'shared allowance ({SHARED:.0%})':40s} {(total - subtotal) / 1e6:8.4f} mm2")
    print(f"{'estimate':40s} {total / 1e6:8.4f} mm2")
    print(f"{'margin to planning figure':40s} {PLANNING_MM2 - total / 1e6:8.4f} mm2 "
          f"(planning {PLANNING_MM2} mm2)")
    print(f"{'drawn MiM plate area':40s} {plate_area_um2() / 1e6:8.4f} mm2")


if __name__ == "__main__":
    main()

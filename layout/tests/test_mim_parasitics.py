"""PDK-free checks on the committed MiM parasitic record and ratio file."""

import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

STUDY = Path(__file__).resolve().parents[1] / "mim_parasitics"
sys.path.insert(0, str(STUDY))

import run  # noqa: E402


def vmim_errors(shapes: list) -> list[str]:
    """Violations of the published Vmim rules, on both axes and all four edges."""
    by = {s["name"]: s for s in shapes}
    cut, pitch, count = (by["Vmim"]["rect_um"], by["Vmim"]["array"]["pitch_um"],
                         by["Vmim"]["array"]["count"])
    errors = []
    for axis, label in enumerate("xy"):
        size = round(cut[axis + 2] - cut[axis], 3)
        if size != 0.42:  # TV1.a
            errors.append(f"{label} size {size}")
        if round(pitch[axis] - size, 3) < 0.42:  # TV1.b
            errors.append(f"{label} space {pitch[axis] - size:.3f}")
    for name, rule in (("MIM", 0.36), ("TopMetal1 top plate", 0.42), ("Metal5 bottom plate", 0.1)):
        box = by[name]["rect_um"]
        for axis, label in enumerate("xy"):
            last = cut[axis + 2] + (count[axis] - 1) * pitch[axis]
            for side, margin in (("low", cut[axis] - box[axis]), ("high", box[axis + 2] - last)):
                if round(margin, 3) < rule:
                    errors.append(f"{name} {side} {label} enclosure {margin:.3f}")
    return errors


class SelectedRatioTest(unittest.TestCase):
    def test_source_matches_its_record(self):
        rid = re.search(r"Source record : records/(\S+)/", run.SOURCE.read_text()).group(1)
        data = json.loads((STUDY / "records" / rid / "record.json").read_text())
        sel = run.selected_values(run.SOURCE)
        for plate in ("bot", "top"):
            self.assertTrue(math.isclose(
                sel[f"mim_cpar_{plate}_ratio"],
                data["ratios_others_ac_ground"][plate]["under_route"], rel_tol=1e-4))

    def test_netlist_parser_folds_internal_nodes(self):
        got = run.parse_netlist(
            "C$1 MINUS__t0 PLUS__t0 3.758e-12\nCcc_M MINUS ROUTE__par 1e-13\nCPLUS PLUS vsubs 2e-14\n")
        self.assertAlmostEqual(got["device_ff"], 3758.0)
        self.assertAlmostEqual(got["caps_ff"]["MINUS-ROUTE"], 100.0)

    def test_inputs_differ_only_by_the_route(self):
        bare, routed = (json.loads((STUDY / "inputs" / f"{n}.json").read_text())
                        for n in ("bare", "under_route"))
        self.assertEqual(routed["shapes"][:-1], bare["shapes"])
        self.assertEqual(routed["labels"][:-1], bare["labels"])
        self.assertEqual(routed["shapes"][-1]["layer"], [50, 0])

    def test_vmim_published_dimensions(self):
        """Neither DRC deck sizes Vmim, so check the drawn arrays here."""
        for name in ("bare", "under_route", "negative_mim_c"):
            with self.subTest(name):
                shapes = json.loads((STUDY / "inputs" / f"{name}.json").read_text())["shapes"]
                self.assertEqual(vmim_errors(shapes), [])

    def test_vmim_check_sees_each_axis_and_edge(self):
        shapes = json.loads((STUDY / "inputs" / "bare.json").read_text())["shapes"]
        index = next(i for i, s in enumerate(shapes) if s["name"] == "Vmim")
        x0, y0, x1, y1 = shapes[index]["rect_um"]
        planted = {
            "x size": ("rect_um", [x0, y0, x1 + 0.01, y1]),
            "y size": ("rect_um", [x0, y0, x1, y1 + 0.01]),
            "x pitch": ("array", {"pitch_um": [0.5, 1.26], "count": [39, 39]}),
            "y pitch": ("array", {"pitch_um": [1.26, 0.5], "count": [39, 39]}),
            "left edge": ("rect_um", [0.1, y0, 0.52, y1]),
            "bottom edge": ("rect_um", [x0, 0.1, x1, 0.52]),
            "right edge": ("array", {"pitch_um": [1.26, 1.26], "count": [40, 39]}),
            "top edge": ("array", {"pitch_um": [1.26, 1.26], "count": [39, 40]}),
        }
        for label, (key, value) in planted.items():
            with self.subTest(label):
                bad = [dict(s) for s in shapes]
                bad[index][key] = value
                self.assertNotEqual(vmim_errors(bad), [])


class NativeDrcCoverageTest(unittest.TestCase):
    EXPECTED = ["M1.a", "MIM.c", "MIM.d"]

    def test_complete_run_passes(self):
        run.check_native_run(0, "DRC Check Passed", self.EXPECTED, {}, self.EXPECTED)
        run.check_native_run(1, "violations", self.EXPECTED, {"MIM.c": 5}, self.EXPECTED)

    def test_failed_or_partial_run_is_rejected(self):
        for label, args in {
            "worker exception": (0, "ERROR | mim generated an exception: exit 1", self.EXPECTED, {}),
            "crash": (1, "Traceback (most recent call last):", self.EXPECTED, {"MIM.c": 5}),
            "missing table": (0, "", ["M1.a"], {}),
            "exit 1, nothing reported": (1, "", self.EXPECTED, {}),
        }.items():
            with self.subTest(label), self.assertRaises(RuntimeError):
                run.check_native_run(*args, self.EXPECTED)


class NativeDrcVersionTest(unittest.TestCase):
    def native_drc(self, output):
        """Run native_drc with the PDK runner replaced by one that logs `output`."""
        rules = json.loads(run.NATIVE_RULES.read_text())["mim"]
        cats = "".join(f"<category><name>{r}</name></category>" for r in rules)

        def fake(cmd, cwd=None, ok=(0,)):
            work = Path(next(a for a in cmd if a.startswith("--run_dir=")).split("=", 1)[1])
            work.mkdir()
            (work / "a.lyrdb").write_text(
                f"<report-database><categories>{cats}</categories><items/></report-database>")
            return 0, output

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(run, "run_status", fake):
            tmp = Path(tmp)
            return run.native_drc(tmp, tmp / "a.gds", "a", tmp / "work", tmp / "out.lyrdb", table="mim")

    def test_executable_version_is_recorded_not_the_python_package(self):
        got = self.native_drc("x | INFO    | KLayout version detected: 0.30.13\n")
        self.assertEqual(got["klayout_executable"], "0.30.13")
        self.assertNotIn(got["klayout_executable"], run.KLAYOUT_PY)

    def test_unknown_or_ambiguous_version_is_rejected(self):
        for output in ("", "KLayout version detected: 0.30.12\nKLayout version detected: 0.30.13\n"):
            with self.subTest(output), self.assertRaises(RuntimeError):
                self.native_drc(output)


class RfSignTest(unittest.TestCase):
    def test_superposition_needs_signed_terms(self):
        point = {"hz": 1e9, "cbot_ff": 25.22815, "ctop_ff": -0.025614, "cboth_ff": 25.20253}
        run.check_superposition([point])
        with self.assertRaises(RuntimeError):
            run.check_superposition([{**point, "ctop_ff": 0.025614}])


if __name__ == "__main__":
    unittest.main()

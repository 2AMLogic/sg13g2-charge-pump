"""PDK-free checks on the committed MiM parasitic record and ratio file."""

import json
import math
import re
import sys
import unittest
from pathlib import Path

STUDY = Path(__file__).resolve().parents[1] / "mim_parasitics"
sys.path.insert(0, str(STUDY))

import run  # noqa: E402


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
        """Neither DRC deck sizes Vmim, so check the drawn array here."""
        shapes = json.loads((STUDY / "inputs" / "bare.json").read_text())["shapes"]
        by = {s["name"]: s for s in shapes}
        via, pitch, count = (by["Vmim"]["rect_um"], by["Vmim"]["array"]["pitch_um"][0],
                             by["Vmim"]["array"]["count"][0])
        size = via[2] - via[0]
        last = via[2] + (count - 1) * pitch
        self.assertAlmostEqual(size, 0.42)  # TV1.a
        self.assertGreaterEqual(pitch - size, 0.42)  # TV1.b
        for name, rule in (("MIM", 0.36), ("TopMetal1 top plate", 0.42), ("Metal5 bottom plate", 0.1)):
            box = by[name]["rect_um"]
            self.assertGreaterEqual(round(via[0] - box[0], 3), rule, name)
            self.assertGreaterEqual(round(box[2] - last, 3), rule, name)


if __name__ == "__main__":
    unittest.main()

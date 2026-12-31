import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "layout/area_budget"), str(ROOT / "sim")]

import budget  # noqa: E402
from harness import soa  # noqa: E402
from harness.fragments import read_fragment  # noqa: E402


class AreaBudgetTest(unittest.TestCase):
    def test_every_pdk_device_is_budgeted(self):
        text = read_fragment(budget.NETLIST)
        mos, mim, poly, _ = budget.netlist_quantities(text)
        # soa.inventory is the independent flattening of the same netlist.
        names = {d[0] for d in mos + mim + poly}
        expected = {n for n, d in soa.inventory(text).items() if d.model != "mim_plate_par"}
        self.assertEqual(expected - names, set())

    def test_unrecognised_capacitor_is_rejected(self):
        text = read_fragment(budget.NETLIST) + "\nXCnew a 0 cap_cmim w=50u l=50u m=1\n"
        with self.assertRaisesRegex(ValueError, "xcnew"):
            budget.budget(text)

    def test_estimate_matches_the_row_10_planning_figure(self):
        total = sum(budget.budget().values()) * (1 + budget.SHARED) / 1e6
        self.assertLess(total, budget.PLANNING_MM2)
        spec = (ROOT / "spec/target-spec.md").read_text()
        row = next(line for line in spec.splitlines() if line.startswith("| 10 |"))
        target = row.split("|")[3]
        self.assertIn("`OPEN`", target)
        self.assertIn(f"planning estimate {budget.PLANNING_MM2} mm²", target)


if __name__ == "__main__":
    unittest.main()

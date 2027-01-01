"""Harness tests that need neither a PDK nor ngspice (a stub PDK directory).

    python3 -m pytest sim/tests
"""

import contextlib
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))

from harness import cli, toolchain  # noqa: E402
from harness.corners import (  # noqa: E402
    DEFAULT_TEMPERATURES_C, build_grid, resolve_corners, sabotage, supply_points)
from harness.pdk import find_pdk  # noqa: E402
from harness.runner import compose_deck  # noqa: E402
from harness.testbench import load  # noqa: E402

CORNERS = ("tt", "ff", "ss", "fs", "sf")
MODELS = ("cornerMOShv.lib", "cornerMOSlv.lib", "cornerCAP.lib")


class StubPdk(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "ihp-sg13g2"
        models = self.root / "libs.tech/ngspice/models"
        models.mkdir(parents=True)
        for name in MODELS:
            (models / name).touch()
        (self.root / ".fetched-version").write_text("0.3.0\n")
        env = mock.patch.dict(os.environ, {"SG13G2_PDK_PATH": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("PDK", None)
        self.tb = load(SIM / "smoke")

    def add_osdi(self):
        for path in find_pdk(SIM).osdi_files:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"stub")

    def grid(self, corners):
        supplies = supply_points(self.tb.nominal_supply_v, self.tb.supply_tolerance)
        return build_grid(corners, DEFAULT_TEMPERATURES_C, supplies)


class Composition(StubPdk):
    def test_full_matrix_is_45_distinct_decks_with_matching_sections(self):
        pdk = find_pdk(SIM)
        points = self.grid(resolve_corners(["mos"]))
        decks = [compose_deck(self.tb, pdk, p) for p in points]
        # Compare without the header comments, which name the point anyway.
        bodies = {"\n".join(l for l in d.splitlines() if not l.startswith("*")) for d in decks}
        self.assertEqual((len(decks), len(bodies)), (45, 45))
        for point, deck in zip(points, decks):
            libs = re.findall(r'^\.lib "(.*)" (\S+)$', deck, re.M)
            mos = f"mos_{point.corner.name}"
            self.assertEqual(
                [(Path(path).name, section) for path, section in libs],
                list(zip(MODELS, (mos, mos, "cap_typ"))))

    def test_deck_order_and_unquoted_osdi_loads(self):
        deck = compose_deck(self.tb, find_pdk(SIM), self.grid(resolve_corners(["tt"]))[0])
        self.assertLess(deck.rindex("\n.lib "), deck.index("\n.param "))
        control = deck[deck.index(".control"):].splitlines()
        loads = control[1:5]
        self.assertTrue(all(l.startswith(f"pre_osdi {self.root}/") for l in loads), loads)
        self.assertNotIn('"', "".join(loads))

    def test_sabotage_composes_typical_everywhere(self):
        pdk = find_pdk(SIM)
        for point in self.grid(sabotage(resolve_corners(["mos"]))):
            sections = re.findall(r'^\.lib ".*" (\S+)$', compose_deck(self.tb, pdk, point), re.M)
            self.assertEqual(sections, ["mos_tt", "mos_tt", "cap_typ"])


class Preflight(StubPdk):
    def run_cli(self):
        err = io.StringIO()
        with mock.patch.object(cli, "ngspice_version", return_value="ngspice-46"), \
                mock.patch.object(cli, "run_grid", side_effect=AssertionError("simulated")), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            rc = cli.main(["run", str(SIM / "smoke"), "--corners", "tt", "--no-write"])
        return rc, err.getvalue()

    def test_pins_match_the_stub_release(self):
        self.assertEqual(find_pdk(SIM).version, "0.3.0")
        self.assertEqual(toolchain.check("0.3.0", "ngspice-46", "3.12", toolchain.load_pins(SIM)), [])

    def test_wrong_release_exits_3(self):
        self.add_osdi()
        (self.root / ".fetched-version").write_text("0.2.0\n")
        rc, err = self.run_cli()
        self.assertEqual(rc, 3, err)

    def test_old_ngspice_is_drift(self):
        drifts = toolchain.check("0.3.0", "ngspice-45", "3.12", toolchain.load_pins(SIM))
        self.assertEqual([d.tool for d in drifts], ["ngspice"])

    def test_missing_osdi_stops_before_simulating(self):
        rc, err = self.run_cli()
        self.assertEqual(rc, 1)
        self.assertIn("build-osdi.sh", err)

    def test_build_script_check_fails_when_osdi_is_missing(self):
        proc = subprocess.run(
            [str(SIM / "tools/build-osdi.sh"), "--check"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("MISSING", proc.stderr)

    def test_only_run_builds_the_toolchain_summary(self):
        self.add_osdi()
        (self.root / ".fetched-version").write_text("0.2.0\n")
        pins = toolchain.load_pins(SIM)
        expected = toolchain.summary(
            toolchain.check("0.2.0", "ngspice-46", "%d.%d.%d" % sys.version_info[:3], pins),
            pins, allowed=True)
        work = str(self.root / "work")
        for command, target in (("run", "_simulate_and_record"), ("selftest", "run_grid")):
            # Stop at the first step past the preflight; nothing is simulated.
            with mock.patch.object(cli, "ngspice_version", return_value="ngspice-46"), \
                    mock.patch.object(toolchain, "summary", wraps=toolchain.summary) as summary, \
                    mock.patch.object(cli, target, side_effect=RuntimeError("past")) as past, \
                    contextlib.redirect_stderr(io.StringIO()), \
                    contextlib.redirect_stdout(io.StringIO()):
                argv = [command, str(SIM / "smoke"), "--corners", "tt,ss",
                        "--workdir", work, "--allow-toolchain-drift"]
                if command == "run":
                    argv.append("--no-write")
                with self.assertRaisesRegex(RuntimeError, "past"):
                    cli.main(argv)
            if command == "run":
                summary.assert_called_once()
                self.assertIn(expected, past.call_args.args)
            else:
                summary.assert_not_called()


if __name__ == "__main__":
    unittest.main()

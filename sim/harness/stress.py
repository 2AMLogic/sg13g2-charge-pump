"""The live device-stress check: wiring :mod:`soa` to an ngspice run.

BLOCK-SPECIFIC LAYER on the generic core. :mod:`soa` scores sampled
waveforms; this module gets them from a harness run and hands the report to
``runner.PointResult`` and the record.

One :class:`Stress` is planned per point before the deck is composed:

1. ``Stress.plan`` reads the transient statement (:func:`waveform.transient`)
   for the planned stop time, and builds the checker's inventory from the
   deck's own circuit text (``runner.compose_circuit(..., inventory=True)``:
   the same lines ngspice reads, with the fragment inlined and the PDK model
   libraries left out). ``soa.nodes`` then names every node to save,
   hierarchical ones included.
2. ``export_lines`` adds the two control-block lines that make ngspice write
   those node voltages and the time vector, at the solver's own timesteps.
3. After the run, ``score`` reads the file back and calls ``soa.score`` with
   the point's corner, temperature and planned stop time.

Nothing here raises for a point that cannot be checked: the report comes back
``{"verdict": "UNSCORED", "reason": ...}`` and ``runner`` fails the point.
A testbench with no ``tran`` analysis has nothing to check; its points say so
and are not failed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from . import soa, waveform
from .corners import PvtPoint

#: Verdict of a point the checker did not score; ``reason`` says why.
UNSCORED = "UNSCORED"

_NO_TRANSIENT = "no tran analysis in this testbench: no transient was checked"


def unscored(reason: str) -> dict:
    return {"verdict": UNSCORED, "reason": reason}


@dataclass
class Stress:
    """What one point needs to be stress-checked, decided before the deck exists."""

    point: PvtPoint
    wave_path: Path
    #: The testbench has a transient, so the point is meant to be scored.
    applicable: bool
    stop_time_s: float | None = None
    devices: Mapping[str, soa.Device] | None = None
    nodes: tuple[str, ...] = ()
    #: Why the point cannot be scored; ``None`` when it can be.
    problem: str | None = None

    @classmethod
    def plan(cls, tb, point: PvtPoint, wave_path: Path, circuit_text: str) -> "Stress":
        """Plan the check for ``point`` of testbench ``tb``.

        ``circuit_text`` is the deck's circuit in inventory form
        (``runner.compose_circuit(..., inventory=True)`` joined).
        """
        try:
            tran = waveform.transient(tb.analyses)
        except waveform.WaveformError as exc:
            return cls(point, wave_path, True, problem=str(exc))
        if tran is None:
            return cls(point, wave_path, False, problem=_NO_TRANSIENT)
        plan = cls(point, wave_path, True, stop_time_s=tran.tstop_s)
        try:
            # A deck that hides a device, or names one the checker cannot
            # rate, is refused here: the point will be failed, not skipped.
            plan.devices = soa.inventory(circuit_text)
            plan.nodes = soa.nodes(plan.devices)
        except soa.SoaError as exc:
            plan.problem = f"the checker refused the deck: {exc}"
        return plan

    @property
    def export_lines(self) -> list[str]:
        """Control-block lines saving the waveforms; none when there is
        nothing to save."""
        if self.problem is not None:
            return []
        return waveform.export_lines(self.wave_path, self.nodes)

    def score(self) -> dict:
        """The point's stress report: ``soa.Report.as_dict`` plus the planned
        stop time and sample count, or ``UNSCORED`` with the reason."""
        if self.problem is not None:
            return unscored(self.problem)
        try:
            time, voltages = waveform.read(self.wave_path, self.nodes)
            report = soa.score(
                self.devices, time, voltages, corner=self.point.corner.name,
                temp_c=self.point.temp_c, stop_time_s=self.stop_time_s,
            )
        except (soa.SoaError, waveform.WaveformError) as exc:
            return unscored(f"{exc} ({self.wave_path.name})")
        return {
            "verdict": report.verdict, "corner": report.corner, "temp_c": report.temp_c,
            "stop_time_s": self.stop_time_s, "samples": len(time), "devices": len(self.devices),
            "results": [asdict(result) for result in report.results],
        }


_ORDER = {soa.PASS: 0, UNSCORED: 1, soa.INCOMPLETE: 2, soa.FAIL: 3}


def overall(verdicts: Sequence[str]) -> str:
    """One verdict for a run from its points': the worst by
    ``PASS < UNSCORED < INCOMPLETE < FAIL``. ``UNSCORED`` when there is none."""
    return max(verdicts, key=_ORDER.__getitem__) if verdicts else UNSCORED

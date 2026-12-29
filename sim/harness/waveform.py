"""Saving transient node voltages out of an ngspice batch run, and reading
them back.

GENERIC CORE. A testbench's ``analyses`` run inside the deck's ``.control``
block; :func:`export_lines` adds, after them, the two commands that write the
time vector and the given node voltages to a file, and :func:`read` parses
that file back into the samples :func:`soa.score` (or any other consumer)
takes. Nothing here resamples or interpolates: the file holds the solver's own
timesteps, so an excursion between two of them is not seen.

``wrdata`` writes ``(scale, value)`` pairs per vector in columns, with
``numdgt`` significant digits (the deck sets 10). ``time`` is listed first so
the file carries its own time column twice; :func:`read` checks the two agree,
which is what catches the current plot not being the transient (``setplot``
in :data:`EXPORT_PLOT` fails loudly in that case, and so does ``time`` not
existing). A vector that does not exist makes ngspice print ``Error: no such
vector`` and exit 0, which ``runner`` reads as a failed point.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


class WaveformError(ValueError):
    """A transient statement or waveform file that cannot be used."""


#: The plot ngspice names the first transient analysis. The export selects
#: it explicitly so the analysis order in a manifest does not matter.
EXPORT_PLOT = "tran1"

_SUFFIXES = {"": 1.0, "t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "mil": 25.4e-6,
             "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18}
_NUMBER = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(meg|mil|[tgkmunpfa])?")
_TRAN = re.compile(r"tran\b", re.IGNORECASE)


def number(text: str) -> float | None:
    """A SPICE number with its scale suffix (``10n``, ``2.5meg``, ``1e-6``),
    else ``None``."""
    match = _NUMBER.fullmatch(text)
    return float(match[1]) * _SUFFIXES[match[2] or ""] if match else None


@dataclass(frozen=True)
class Transient:
    """One ``tran tstep tstop [tstart [tmax]] [uic]`` statement."""

    tstep_s: float
    tstop_s: float
    tstart_s: float = 0.0


def transient(analyses: Sequence[str]) -> Transient | None:
    """The testbench's transient analysis, or ``None`` when it has none.

    Exactly one is accepted: with two, nothing says which transient is the one
    to check. The statement must be spelled ``tran`` (any case); ngspice's
    command abbreviations are not guessed at, so a deck that uses one is
    reported as having no transient rather than scored on a guess.
    """
    found = [a.strip() for a in analyses if _TRAN.match(a.strip())]
    if not found:
        return None
    if len(found) > 1:
        raise WaveformError(f"{len(found)} tran analyses ({'; '.join(found)}): cannot tell which transient to score")
    words = found[0].split()
    values = []
    for word in words[1:]:
        if word.lower() == "uic":
            break
        value = number(word)
        if value is None:
            raise WaveformError(f"{found[0]!r}: cannot read {word!r} as a time")
        values.append(value)
    if len(values) < 2:
        raise WaveformError(f"{found[0]!r}: no planned stop time")
    tstep, tstop, tstart = (values + [0.0, 0.0])[:3]
    if tstop <= 0:
        raise WaveformError(f"{found[0]!r}: stop time must be positive")
    return Transient(tstep, tstop, tstart)


def export_lines(path: Path | str, nodes: Sequence[str]) -> list[str]:
    """Control-block lines that write ``time`` and the voltages of ``nodes``
    (as ngspice names them, lower case) to ``path``.

    ``wrdata`` cannot quote its file name, so a path containing whitespace is
    refused here rather than written as a truncated name.
    """
    text = os.path.abspath(os.fspath(path))
    if any(ch.isspace() for ch in text):
        raise WaveformError(f"waveform path {text!r} contains whitespace; wrdata cannot quote it")
    vectors = " ".join(["time", *(f"v({node})" for node in nodes)])
    return [f"setplot {EXPORT_PLOT}", f"wrdata {text} {vectors}"]


def read(path: Path | str, nodes: Sequence[str]) -> tuple[list[float], dict[str, list[float]]]:
    """``(time, {node: samples})`` from a file :func:`export_lines` wrote.

    Every row must have one ``(scale, value)`` pair for ``time`` and for each
    node, in order, and the scale column of every pair must equal the time
    column. Values are kept as written; finiteness is the caller's to judge.
    """
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise WaveformError(f"cannot read waveform {path}: {exc}") from exc
    rows: list[list[float]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append([float(token) for token in line.split()])
        except ValueError:
            raise WaveformError(f"{path}: line {lineno} is not a row of numbers") from None
    width = 2 * (len(nodes) + 1)
    if not rows:
        raise WaveformError(f"{path}: no samples")
    if any(len(row) != width for row in rows):
        raise WaveformError(f"{path}: expected {width} columns (time and {len(nodes)} node(s) in scale, value pairs), "
                            f"got {sorted({len(row) for row in rows})}")
    for row in rows:
        if len(set(row[0::2])) != 1:
            raise WaveformError(f"{path}: a scale column disagrees with the time column at t = {row[0]!r} s")
    time = [row[0] for row in rows]
    voltages = {node: [row[2 * i + 3] for row in rows] for i, node in enumerate(nodes)}
    return time, voltages

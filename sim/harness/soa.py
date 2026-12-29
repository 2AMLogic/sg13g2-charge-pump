"""Transient terminal stress checker for SG13G2 devices.

BLOCK-SPECIFIC LAYER on the generic core. CLAUDE.md requires every device to
stay inside its rating at every instant; this module scores every terminal
pair of every PDK device in a deck over a whole transient, against the table
in ``soa_limits.json``. Ported from ``2AMLogic/sky130-charge-pump``
``sim/harness/soa.py`` (commit c6c41a6); unlike it, this scores sampled
waveforms (so a peak has a time), reads gate lengths, and has ``OPEN`` bounds.

Use::

    inv = soa.inventory(netlist_text)
    soa.nodes(inv)                       # the node voltages to save
    report = soa.score(inv, time_s, {"node": [...]}, corner="tt",
                       temp_c=27.0, stop_time_s=10e-6)
    print(report.format())

:mod:`stress` does this for a harness run: it builds the inventory from the
deck ngspice simulated, has the deck save ``soa.nodes(inv)`` over the
transient, and scores what comes back.

Verdicts
--------
Each (device, check) is one :class:`Result`:

``PASS``             within a published bound, at the temperature it is stated for
``FAIL``             over the bound, or a gate shorter than the length the
                     bound is stated for
``OPEN``             no published operating limit; the peak is reported
``OFF_TEMPERATURE``  within the bound, but simulated at a temperature other
                     than the one the bound is stated for

The report is ``FAIL`` with any ``FAIL``, else ``INCOMPLETE`` with any result
that is not ``PASS``, else ``PASS``. Only ``PASS`` is :attr:`Report.ok`.

Waveforms
---------
``time_s`` must start at 0 and reach ``stop_time_s``, so a late-starting or
truncated run is refused. Whether the run contains a shutdown is decided by
the testbench stimulus, not here. Peaks are taken over the samples given:
an excursion between two solver timesteps is not seen.

Deck rules
----------
PDK devices are ``X`` cards; ``X`` cards naming a ``.subckt`` defined in the
deck are walked into. Ideal elements and sources are ignored. Everything that
could hide a device is an error: an unknown subcircuit, a raw semiconductor
card, ``.include`` / ``.lib``, conditional topology, ``.option scale``.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from .strict_json import no_duplicate_keys
from .testbench import _logical_lines, directive_kind

LIMITS_PATH = Path(__file__).with_name("soa_limits.json")

OPEN = "OPEN"
PASS = "PASS"
FAIL = "FAIL"
OFF_TEMPERATURE = "OFF_TEMPERATURE"
INCOMPLETE = "INCOMPLETE"

#: PDK subcircuit -> (family, terminal names in card order).
_MOS_TERMINALS = ("drain", "gate", "source", "body")
_RES_TERMINALS = ("r1", "r2", "body")
DEVICES: dict[str, tuple[str, tuple[str, ...]]] = {
    "sg13_hv_nmos": ("nmos", _MOS_TERMINALS),
    "sg13_lv_nmos": ("nmos", _MOS_TERMINALS),
    "sg13_hv_pmos": ("pmos", _MOS_TERMINALS),
    "sg13_lv_pmos": ("pmos", _MOS_TERMINALS),
    "cap_cmim": ("mim", ("plus", "minus")),
    "rsil": ("resistor", _RES_TERMINALS),
    "rppd": ("resistor", _RES_TERMINALS),
    "rhigh": ("resistor", _RES_TERMINALS),
    "dantenna": ("dantenna", ("anode", "cathode")),
    "dpantenna": ("dpantenna", ("anode", "cathode")),
    "isolbox": ("isolbox", ("isosub", "nwell", "sub")),
}

#: The net name standing for the p-substrate in a check.
SUBSTRATE = "substrate"


def _magnitude(a: str, b: str) -> tuple[str, str, bool]:
    return (a, b, True)


def _junction(prefix: str, anode: str, cathode: str) -> dict[str, tuple[str, str, bool]]:
    """Forward is V(anode) - V(cathode), reverse its negation. Which terminal
    is the anode is the whole content of a junction check."""
    return {f"{prefix}_forward": (anode, cathode, False), f"{prefix}_reverse": (cathode, anode, False)}


_GATE_AND_CHANNEL = {
    "vgs": _magnitude("gate", "source"),
    "vgd": _magnitude("gate", "drain"),
    "vgb": _magnitude("gate", "body"),
    "vds": _magnitude("drain", "source"),
}

#: family -> check -> (terminal a, terminal b, magnitude?). The peak is the
#: maximum of |V(a)-V(b)| for a magnitude, else of the signed V(a)-V(b).
CHECKS: dict[str, dict[str, tuple[str, str, bool]]] = {
    "nmos": {**_GATE_AND_CHANNEL,
             **_junction("bs", "body", "source"), **_junction("bd", "body", "drain")},
    "pmos": {**_GATE_AND_CHANNEL,
             **_junction("bs", "source", "body"), **_junction("bd", "drain", "body"),
             **_junction("well", SUBSTRATE, "body")},
    "mim": {"plate": _magnitude("plus", "minus")},
    "resistor": {"ends": _magnitude("r1", "r2"), "body_1": _magnitude("r1", "body"),
                 "body_2": _magnitude("r2", "body")},
    "dantenna": {"forward": ("anode", "cathode", False), "reverse": ("cathode", "anode", False)},
    "dpantenna": {"forward": ("anode", "cathode", False), "reverse": ("cathode", "anode", False),
                  **_junction("well", SUBSTRATE, "cathode")},
    "isolbox": {**_junction("isosub_nwell", "isosub", "nwell"), **_junction("sub_nwell", "sub", "nwell")},
}


class SoaError(ValueError):
    """An input the checker refuses rather than skips."""


# --------------------------------------------------------------------------
# Limits

@dataclass(frozen=True)
class Bound:
    """One table row. ``volts`` is ``None`` for ``OPEN``."""

    volts: float | None
    temp_c: float | None = None
    min_length_um: float | None = None
    source: str = ""
    note: str = ""


Limits = dict[str, dict[str, Bound]]


def _finite(value: object) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _bound(where: str, row: Mapping) -> Bound:
    unknown = set(row) - {"bound_v", "temp_c", "min_length_um", "source", "note"}
    if unknown:
        raise SoaError(f"{where}: unknown field(s) {sorted(unknown)}")
    volts = row.get("bound_v")
    if volts == OPEN:
        return Bound(None, note=row.get("note", ""))
    if not _finite(volts) or volts <= 0:
        raise SoaError(f"{where}: bound_v must be a positive number or {OPEN!r}, got {volts!r}")
    if not str(row.get("source", "")).strip():
        raise SoaError(f"{where}: a numeric bound needs a source")
    if not _finite(row.get("temp_c")):
        raise SoaError(f"{where}: a numeric bound needs the temp_c it is stated at")
    length = row.get("min_length_um")
    if length is not None and (not _finite(length) or length <= 0):
        raise SoaError(f"{where}: min_length_um must be a positive number, got {length!r}")
    return Bound(float(volts), float(row["temp_c"]), length, row["source"], row.get("note", ""))


def load_limits(path: Path = LIMITS_PATH) -> Limits:
    """The limits table. It must give every device type exactly the checks of
    its family, so a row cannot be dropped silently."""
    try:
        table = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=no_duplicate_keys)
        devices = table["devices"]
        if set(devices) != set(DEVICES):
            raise SoaError(f"{path}: device types differ from the checker's: {sorted(set(devices) ^ set(DEVICES))}")
        limits: Limits = {}
        for model, entry in devices.items():
            family = DEVICES[model][0]
            rows = entry["checks"]
            if entry["family"] != family or set(rows) != set(CHECKS[family]):
                raise SoaError(f"{path}: {model} must be family {family!r} with checks {list(CHECKS[family])}")
            limits[model] = {check: _bound(f"{path}: {model}.{check}", rows[check]) for check in CHECKS[family]}
    except SoaError:
        raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SoaError(f"{path}: unreadable limits table: {exc!r}") from exc
    return limits


# --------------------------------------------------------------------------
# Inventory

@dataclass(frozen=True)
class Device:
    """One PDK device resolved to the top level. ``length_um`` is ``None``
    when the card does not give a gate length that can be read."""

    name: str
    model: str
    nets: tuple[str, ...]
    length_um: float | None = None


_SUFFIXES = {"": 1.0, "t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "mil": 25.4e-6,
             "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18}
_NUMBER = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)(meg|mil|[tgkmunpfa])?")
_ASSIGN = re.compile(r"([a-z_]\w*)\s*=(?!=)")
_REFERENCE = re.compile(r"\{\s*([a-z_]\w*)\s*\}|([a-z_]\w*)")

#: Cards that instantiate a semiconductor without naming a PDK subcircuit.
_RAW_SEMICONDUCTOR = ("m", "q", "d", "j", "z", "n")


def _assignments(text: str) -> dict[str, str]:
    """``name -> raw value text`` of every ``name=value`` in ``text``."""
    parts = _ASSIGN.split(text)
    return {name: value.strip() for name, value in zip(parts[1::2], parts[2::2])}


def _value(text: str, scope: Mapping[str, float | None]) -> float | None:
    """A literal number or a bare parameter reference; ``None`` for anything
    else (expressions are not evaluated)."""
    number = _NUMBER.fullmatch(text)
    if number:
        return float(number[1]) * _SUFFIXES[number[2] or ""]
    reference = _REFERENCE.fullmatch(text)
    if reference:
        return scope.get(reference[1] or reference[2])
    return None


@dataclass
class _Block:
    ports: list[str]
    defaults: dict[str, str]
    cards: dict[str, tuple[str, list[str], dict[str, str]]]
    params: dict[str, list[str | None]]


def inventory(*texts: str) -> dict[str, Device]:
    """Every PDK device instance of ``texts`` (read in order as one deck),
    keyed by hierarchical name, on top-level nets. ``gnd`` is ground ``0``."""
    top = _Block([], {}, {}, {})
    blocks: dict[str, _Block] = {}
    global_nets = {"0"}
    for text in texts:
        block, conditional, control = top, 0, False
        for _, joined in _logical_lines(text.lower()):
            tokens = joined.split()
            if not tokens:
                continue
            word, kind = tokens[0], directive_kind(tokens[0])
            if control:
                control = kind != ".endc"
                continue
            if kind == ".control":
                control = True
            elif word.startswith(".if"):
                conditional += 1
            elif word == ".endif":
                conditional -= 1
            elif word in (".else", ".elseif"):
                continue
            elif kind in (".include", ".lib"):
                raise SoaError(f"{word!r} could hide devices from the checker; pass the included text instead")
            elif word.startswith((".opt",)) and "scale" in joined:
                raise SoaError(".option scale changes device geometry and is not supported")
            elif conditional and (word.startswith("x") or word[0] in _RAW_SEMICONDUCTOR
                                  or word == ".global" or kind in (".subckt", ".ends", ".end")):
                raise SoaError(f"conditional topology at {word!r}: the checker needs fixed device connections")
            elif kind == ".end":
                break
            elif kind == ".subckt":
                if block is not top:
                    raise SoaError("nested .subckt definitions are not supported")
                match = _ASSIGN.search(joined)
                head = joined[:match.start()] if match else joined
                head = [t for t in head.split() if t != "params:"]
                if len(head) < 2:
                    raise SoaError(".subckt without a name")
                name = head[1]
                if name in blocks or name in DEVICES:
                    raise SoaError(f"duplicate or PDK-shadowing subcircuit {name!r}")
                block = blocks[name] = _Block(head[2:], _assignments(joined[match.start():] if match else ""), {}, {})
            elif kind == ".ends":
                block = top
            elif kind == ".param":
                for name, value in _assignments(joined).items():
                    block.params.setdefault(name, []).append(None if conditional else value)
            elif word == ".global":
                global_nets.update(tokens[1:])
            elif word.startswith("x"):
                match = _ASSIGN.search(joined)
                head = joined[:match.start()] if match else joined
                head = [t for t in head.split() if t != "params:"]
                if len(head) < 3:
                    raise SoaError(f"device call {word!r} names no nets or no subcircuit")
                if word in block.cards:
                    raise SoaError(f"duplicate instance {word!r}")
                block.cards[word] = (head[-1], head[1:-1], _assignments(joined[match.start():] if match else ""))
            elif word[0] in _RAW_SEMICONDUCTOR:
                raise SoaError(f"raw semiconductor card {word!r}: it names no PDK device to rate")
        if conditional or control or block is not top:
            raise SoaError("unterminated .if, .control or .subckt")

    devices: dict[str, Device] = {}

    def resolve(block: _Block, inherited: Mapping, overrides: Mapping) -> dict[str, float | None]:
        scope = dict(inherited)
        for name, text in block.defaults.items():
            scope[name] = overrides[name] if name in overrides else _value(text, scope)
        scope.update({k: v for k, v in overrides.items() if k not in block.defaults})
        for name, values in block.params.items():
            # More than one definition, or one competing with a subcircuit
            # parameter, is ambiguous: leave it unreadable.
            unique = len(set(values)) == 1 and values[0] is not None
            scope[name] = _value(values[0], scope) if unique and name not in block.defaults else None
        return scope

    def walk(block: _Block, scope: Mapping, prefix: str, mapping: Mapping, seen: tuple) -> None:
        for name, (model, nets, params) in block.cards.items():
            instance = prefix + name
            nets = ["0" if net == "gnd" else net for net in nets]
            actual = [net if net == "0" or net in global_nets else mapping.get(net, prefix + net) for net in nets]
            overrides = {key: _value(text, scope) for key, text in params.items()}
            if model in blocks:
                child = blocks[model]
                if model in seen:
                    raise SoaError(f"recursive subcircuit {model!r}")
                if len(child.ports) != len(actual):
                    raise SoaError(f"port-count mismatch on {instance!r} calling {model!r}")
                # A name the caller's scope and the global scope disagree on
                # is ambiguous inside the callee.
                inherited = {**scope, **{k: v if scope.get(k) == v else None for k, v in top_scope.items()}}
                walk(child, resolve(child, inherited, overrides), instance + ".",
                     dict(zip(child.ports, actual)), (*seen, model))
            elif model in DEVICES:
                terminals = DEVICES[model][1]
                if len(actual) != len(terminals):
                    raise SoaError(f"{instance!r}: {model} takes {len(terminals)} nets, got {len(actual)}")
                length = overrides.get("l")
                devices[instance] = Device(instance, model, tuple(actual),
                                           None if length is None else length * 1e6)
            else:
                raise SoaError(f"unknown device type {model!r} on {instance!r}: the checker cannot rate it")

    top_scope = resolve(top, {}, {})
    walk(top, top_scope, "", {}, ())
    return devices


# --------------------------------------------------------------------------
# Scoring

def _nets(device: Device, check: str, substrate: str) -> tuple[str, str]:
    family, terminals = DEVICES[device.model]
    by_terminal = dict(zip(terminals, device.nets))
    by_terminal[SUBSTRATE] = substrate
    a, b, _ = CHECKS[family][check]
    return by_terminal[a], by_terminal[b]


def nodes(devices: Mapping[str, Device], substrate: str = "0") -> tuple[str, ...]:
    """The non-ground node voltages :func:`score` reads."""
    wanted = {net for device in devices.values() for check in CHECKS[DEVICES[device.model][0]]
              for net in _nets(device, check, substrate)}
    return tuple(sorted(wanted - {"0"}))


@dataclass(frozen=True)
class Result:
    """One check of one device over one run. ``peak_v`` is at ``time_s``, the
    first sample reaching it. ``nets`` are (a, b) of V(a) - V(b); a negative
    junction peak means the junction never went that way."""

    device: str
    model: str
    check: str
    terminals: tuple[str, str]
    nets: tuple[str, str]
    peak_v: float
    time_s: float
    corner: str
    temp_c: float
    bound_v: float | str
    bound_temp_c: float | None
    status: str
    note: str


@dataclass(frozen=True)
class Report:
    corner: str
    temp_c: float
    results: tuple[Result, ...]

    @property
    def verdict(self) -> str:
        statuses = {result.status for result in self.results}
        if FAIL in statuses:
            return FAIL
        return PASS if statuses == {PASS} else INCOMPLETE

    @property
    def ok(self) -> bool:
        return self.verdict == PASS

    def as_dict(self) -> dict:
        return {"verdict": self.verdict, "ok": self.ok, "corner": self.corner, "temp_c": self.temp_c,
                "results": [asdict(result) for result in self.results]}

    @classmethod
    def from_dict(cls, data: Mapping) -> "Report":
        """Rebuild a report :meth:`as_dict` serialised."""
        return cls(data["corner"], data["temp_c"], tuple(Result(**row) for row in data["results"]))

    def format(self) -> str:
        counts = ", ".join(f"{sum(r.status == s for r in self.results)} {s}"
                           for s in (FAIL, OPEN, OFF_TEMPERATURE, PASS))
        lines = [f"SOA: {self.verdict} at corner {self.corner}, {self.temp_c:g} C ({counts})"]
        lines += [f"  {format_result(result)}" for result in self.results]
        return "\n".join(lines)


def format_result(r: Result) -> str:
    """One check's line: status, device, check, terminals and nets, peak and
    when, corner, and the bound (or ``OPEN``)."""
    bound = r.bound_v if r.bound_v == OPEN else f"{r.bound_v:g} V @ {r.bound_temp_c:g} C"
    line = (f"{r.status:<15} {r.device} ({r.model}) {r.check} "
            f"[{r.terminals[0]}-{r.terminals[1]}: {r.nets[0]}, {r.nets[1]}] "
            f"peak {r.peak_v:.3f} V at {r.time_s:.6g} s, corner {r.corner}, bound {bound}")
    return line + (f" -- {r.note}" if r.note and r.status != OPEN else "")


def _samples(name: str, values: Sequence, length: int) -> list[float]:
    values = list(values)
    if len(values) != length:
        raise SoaError(f"{name}: {len(values)} samples against {length} time points")
    if not all(_finite(v) for v in values):
        raise SoaError(f"{name}: samples must be finite numbers")
    return values


def score(devices: Mapping[str, Device], time_s: Sequence[float], voltages: Mapping[str, Sequence[float]],
          *, corner: str, temp_c: float, stop_time_s: float, limits: Limits | None = None,
          substrate: str = "0") -> Report:
    """Score every check of every device over the sampled transient.

    ``voltages`` maps node name (lower case; ground is implied) to samples at
    ``time_s``. ``stop_time_s`` is the planned end of the transient.
    """
    limits = load_limits() if limits is None else limits
    if not devices:
        raise SoaError("no PDK devices to check: an empty inventory is not a clean result")
    if not corner or not _finite(temp_c) or not _finite(stop_time_s) or stop_time_s <= 0:
        raise SoaError("corner, a finite temp_c and a positive stop_time_s are required")
    time = list(time_s)
    time = _samples("time", time, len(time))
    if len(time) < 2 or any(b < a for a, b in zip(time, time[1:])):
        raise SoaError("time must be at least two non-decreasing samples")
    if time[0] != 0:
        raise SoaError(f"time starts at {time[0]!r} s, not 0: startup is not covered")
    if time[-1] < stop_time_s * (1 - 1e-9):
        raise SoaError(f"time ends at {time[-1]!r} s, before stop_time_s {stop_time_s!r}: truncated run")

    waves: dict[str, list[float]] = {"0": [0.0] * len(time)}
    for node in nodes(devices, substrate):
        if node not in voltages:
            raise SoaError(f"no waveform for node {node!r}")
        waves[node] = _samples(f"node {node!r}", voltages[node], len(time))

    results: list[Result] = []
    for device in devices.values():
        family = DEVICES[device.model][0]
        for check, (term_a, term_b, magnitude) in CHECKS[family].items():
            bound = limits.get(device.model, {}).get(check)
            if bound is None:
                raise SoaError(f"limits table has no row for {device.model}.{check}")
            a, b = _nets(device, check, substrate)
            series = [x - y for x, y in zip(waves[a], waves[b])]
            if magnitude:
                series = [abs(v) for v in series]
            peak = max(series)
            status, note = _judge(device, bound, peak, temp_c)
            results.append(Result(
                device.name, device.model, check, (term_a, term_b), (a, b), float(peak),
                float(time[series.index(peak)]), corner, float(temp_c),
                OPEN if bound.volts is None else bound.volts, bound.temp_c, status, note))
    return Report(corner, float(temp_c), tuple(results))


def _judge(device: Device, bound: Bound, peak: float, temp_c: float) -> tuple[str, str]:
    if bound.volts is None:
        return OPEN, bound.note
    off = abs(temp_c - bound.temp_c) > 1e-9
    notes = [f"bound is stated at {bound.temp_c:g} C, run is at {temp_c:g} C"] if off else []
    short = False
    if bound.min_length_um is not None:
        if device.length_um is None:
            raise SoaError(f"{device.name!r}: cannot read gate length l=, which the {device.model} bound depends on")
        short = device.length_um < bound.min_length_um - 1e-9
        if short:
            notes.insert(0, f"gate length {device.length_um:g} um is below the {bound.min_length_um:g} um "
                            "the bound is stated for")
    if short or peak > bound.volts:
        return FAIL, "; ".join(notes)
    return (OFF_TEMPERATURE if off else PASS), "; ".join(notes)

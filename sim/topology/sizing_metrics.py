"""Time-domain meters for the doubler. Currents point into the pump or its loads."""

from bisect import bisect_left, bisect_right
from math import isfinite


DRIFT_LIMIT_V = 1e-3
BALANCE_LIMIT = 0.01  # relative to delivered load charge
BASELINE_LIMIT_V = 2e-3
LOAD_A = 0.010
COUT_F = 2e-9
CYCLES = 8
CURRENTS = ("ivin", "iclk", "iclkb", "ipump", "iload", "iaux")


def window(time, signals, start, stop):
    """Clip piecewise-linear samples to the two exact integration endpoints."""
    if not time[0] <= start < stop <= time[-1]:
        raise ValueError("measurement interval extends outside the transient")
    lo, hi = bisect_right(time, start), bisect_left(time, stop)

    def sample(values, at, right):
        left = right - 1
        if time[left] == at:
            return values[left]
        if time[right] == at:
            return values[right]
        f = (at - time[left]) / (time[right] - time[left])
        return values[left] + f * (values[right] - values[left])

    return ([start, *time[lo:hi], stop],
            {name: [sample(v, start, lo), *v[lo:hi], sample(v, stop, hi)]
             for name, v in signals.items()})


def integral(time, values):
    return sum((t1 - t0) * (a + b) / 2
               for t0, t1, a, b in zip(time, time[1:], values, values[1:]))


def mean(time, values):
    return integral(time, values) / (time[-1] - time[0])


def positive_charge(time, amps):
    """Integral of max(i(t), 0), interpolating an interior crossing of zero."""
    total = 0.0
    for t0, t1, a, b in zip(time, time[1:], amps, amps[1:]):
        dt = t1 - t0
        if a * b < 0:
            positive = max(a, b)
            total += dt * positive ** 2 / (2 * abs(b - a))
        else:
            total += dt * (max(a, 0) + max(b, 0)) / 2
    return total


def loaded(time, signals, *, period, stop, rail):
    """Last eight loaded cycles, compared with the previous eight cycles."""
    if any(not all(map(isfinite, signals[name])) for name in CURRENTS):
        raise ValueError("nonfinite current in the transient")
    duration = CYCLES * period
    t, v = window(time, signals, stop - duration, stop)
    prev_t, prev = window(time, {"out": signals["out"]}, stop - 2 * duration, stop - duration)
    vout = mean(t, v["out"])
    drift = vout - mean(prev_t, prev["out"])

    phases = {}
    for name in ("iclk", "iclkb"):
        charge = positive_charge(t, v[name])
        phases[name] = {
            "rail_v": rail, "frequency_hz": 1 / period,
            "average_source_a": charge / duration, "peak_source_a": max(0.0, max(v[name])),
            "peak_sink_a": max(0.0, -min(v[name])),
            "transient_peak_source_a": max(0.0, max(signals[name])),
            "transient_peak_sink_a": max(0.0, -min(signals[name])),
            "effective_switched_f": charge / (CYCLES * rail),
        }

    def power(volts, amps):
        return mean(t, [u * i for u, i in zip(v[volts], v[amps], strict=True)])

    irail = sum(p["average_source_a"] for p in phases.values())
    pvin, pclk, pout = power("vin", "ivin"), rail * irail, power("out", "iload")
    qload, qpump, qaux = (integral(t, v[n]) for n in ("iload", "ipump", "iaux"))
    if qload <= 0 or pvin + pclk <= 0:
        raise ValueError("nonpositive load charge or total input energy")
    imbalance = qpump - qload - qaux
    dqout = COUT_F * (v["out"][-1] - v["out"][0])
    return {
        "vout_v": vout, "vout_min_v": min(v["out"]), "ripple_vpp": max(v["out"]) - min(v["out"]),
        "drift_v": drift, "load_a": qload / duration, "vin_w": pvin, "clock_w": pclk,
        "load_w": pout, "efficiency": pout / (pvin + pclk), "clock_rail_a": irail, "phases": phases,
        "pump_c": qpump, "load_c": qload, "aux_c": qaux, "delta_cout_c": dqout,
        "periodic_charge_error": abs(imbalance) / qload,
        "kcl_error": abs(imbalance - dqout) / qload,
    }


def exclusions(metrics, verdict):
    """Study screens only. Device verdicts are retained independently."""
    reasons = []
    if abs(metrics["drift_v"]) > DRIFT_LIMIT_V:
        reasons.append("unsettled")
    if max(metrics["periodic_charge_error"], metrics["kcl_error"]) > BALANCE_LIMIT:
        reasons.append("charge balance")
    if abs(metrics["load_a"] - LOAD_A) > 0.001 * LOAD_A:
        reasons.append("load outside 10 mA +/- 0.1%")
    if not 0 < metrics["efficiency"] <= 1:
        reasons.append("power balance")
    if metrics["vout_min_v"] < 5.0:
        reasons.append("below exploratory 5 V screen")
    if verdict == "FAIL":
        reasons.append("device stress")
    return reasons

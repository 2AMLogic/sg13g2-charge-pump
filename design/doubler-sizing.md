# Doubler sizing at 10 mA: no size is proposed (issue #20)

Evidence: [summary](../sim/topology/sizing-records/20261230-055551-903e9d5/summary.md)
and [full points](../sim/topology/sizing-records/20261230-055551-903e9d5/points.json).
Method and screens: [`sim/topology/sizing.md`](../sim/topology/sizing.md). This is a
study result with ideal clocks. It sets no spec row and ratifies no limit.

## Answer

**The size stays unresolved.** Both measured finalists break the published
3.3 V gate-to-source bound of the two cross-coupled NMOS devices (`xmn1`,
`xmn2`) at some corners.

| Finalist (NMOS / PMOS per device, units per phase, clock) | Grid points `FAIL` | Largest \|Vgs\| | Lowest sample at load | Lowest efficiency |
|---|---:|---:|---:|---:|
| 500 / 1250 µm, 150, 25 MHz | 47 of 135 | 3.569 V | 5.442 V | 74.8 % |
| 1000 / 2500 µm, 100, 25 MHz | 24 of 135 | 3.465 V | 5.171 V | 71.9 % |

- Device stress is the only screen that excluded a finalist. All 270 grid
  points and both half-step repeats ran and were scored.
- Most failures are at `VIN` = 3.3 and 3.63 V. Each finalist also has one at
  2.97 V (`ss`, 125 °C, MIM minimum). Both sizes fail at all three MIM sections,
  most often at MIM minimum.
- The peaks fall in the startup and no-load parts of the transient. The clock
  rail is at or below 3.0 V, so clock amplitude alone does not set them.
- The published bound is stated at 27 °C. Failures also occur at 27 °C. A
  within-bound result at −40 or 125 °C is not a pass, and every pair without a
  published bound stays `OPEN`.

The nominal point (`tt`, 27 °C, 3.3 V, typical MIM) did not predict this: both
finalists screen as eligible there. The five historical controls reproduce the
[baseline](../sim/topology/records/20261229-074037-945ae83.md) with 0.00 mV
difference.

Not measured here: the other 22 sizes that were eligible at the nominal point
have no corner grid, including the 50 MHz control size. A next study could
screen more sizes at the failing corners, or change the circuit to limit the
NMOS gate voltage at startup and no load. Neither is simulated.

## Driver load for issue #6

The load is measured, but for sizes that are **not** selected. Use it as a
range for driver work, not as a design target. Values are per phase; the two
phases agree within 3 %. Nominal is `tt`, 27 °C, 3.3 V, typical MIM, at a 3.0 V
rail and 25 MHz. "Corner max" is the largest value on either phase over the
135-point grid (rail 2.97 to 3.0 V).

| | 500 / 1250 µm, 150 units | 1000 / 2500 µm, 100 units |
|---|---:|---:|
| Average source current, nominal / corner max | 7.27 / 7.45 mA | 7.17 / 7.43 mA |
| Peak source current, full transient, corner max | 318 mA | 498 mA |
| Peak sink current, full transient, corner max | 293 mA | 439 mA |
| Effective switched C, nominal / corner max | 97.0 / 100.0 pF | 95.6 / 99.7 pF |

Effective switched capacitance is rail charge per cycle divided by rail
voltage, at 10 mA. It is not the physical flying bank. The summary gives the
corner point for each maximum, and the loaded-window peaks. The
[clock-generator study](clock-generator.md) drives the earlier 100-unit
candidate and was not rerun against these numbers.

## Run notes

The summary was re-rendered from the unchanged `points.json` to report grid
failures and half-step repeats separately. It uses `sizing_report.py` from
`5d513a7` (SHA-256 `8e1d4ad3cfe779fc1d318817b361ae08323e80f0aa93c869ba892207d8c441d6`).
The source hashes in `points.json` identify the files used at collection in `903e9d5`.

The accepted job IDs, PDK identity and hashes are in the summary. Other submits
produced no data used here: capacity refusals, and a full root disk on the
submitting host that stopped three launches and one output download. That
download was collected again from the finished job (`--attach`). Waveforms are
not committed; `points.json` holds their hashes.

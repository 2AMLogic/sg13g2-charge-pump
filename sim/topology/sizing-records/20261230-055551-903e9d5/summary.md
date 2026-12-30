# Doubler sizing at 10 mA

Clock rail min(VIN, 3.0 V), ideal 2 nF output capacitor, 0 Ω ESR. Ripple is peak to peak over eight loaded periods. Area is flying plate area only. Internal driver, level-shifter, oscillator and regulator losses are excluded. Each phase's rail charge is Q+ = ∫max(i, 0) dt, with no energy returned on a falling edge. Clock-rail current is ΣQ+ over the window duration. Efficiency is Pload / (VIN input power + rail voltage × clock-rail current): the clock current is priced at the rail voltage, not at VIN. The [method](../../sizing.md) defines the screens and the charge and power meters. [Full points, per-device checks and source hashes](points.json)

This summary was re-rendered from the saved `points.json` with `sizing_report.py` (SHA-256 `8e1d4ad3cfe779fc1d318817b361ae08323e80f0aa93c869ba892207d8c441d6`). The `sources_sha256` entry for that file identifies the renderer used at collection (SHA-256 `fa1b35dde2e83a08038bcd1dd1b09031b762cc0cf30213a39b3e854afb8f2cc2`).

**No size proposal from this record.** See control deviations, exclusions and corner coverage below.

## Baseline reproduction

Tolerance ±2 mV against record `20261229-074037-945ae83`.

| Control | No load (V) | 10 mA (V) | Delta no load / 10 mA (mV) | Result |
|---|---:|---:|---:|---|
| doubler_vclk3.0_ss_125c_2.97v | 5.7515 | 5.5199 | +0.00 / +0.00 | within tolerance |
| doubler_vclk3.0_ff_-40c_3.63v | 6.3801 | 6.1756 | +0.00 / +0.00 | within tolerance |
| doubler_vclk3.0_ff_125c_3.63v | 6.4114 | 6.1909 | +0.00 / +0.00 | within tolerance |
| doubler_vclk3.0_tt_27c_3.30v | 6.0811 | 5.8658 | +0.00 / +0.00 | within tolerance |
| doubler_vclk3.0_ss_-40c_2.97v | 5.7311 | 5.5145 | +0.00 / +0.00 | within tolerance |

## Nominal sweep

Drift limit 1 mV. Periodic charge and KCL residuals each at most 1% of load charge.

| Size | Mean Vout (V) | Ripple (mVpp) | η (%) | Clock rail (mA) | Plate area (mm²) | Drift (mV) | Charge / KCL error (%) | SOA | Screen |
|---|---|---|---|---|---|---|---|---|---|
| 500 / 1250 µm, 50 units/phase, 25 MHz | 5.1818 | 71.52 | 76.19 | 11.67 | 0.250 | -0.035 | 0.008 / 0.007 | FAIL | device stress |
| 500 / 1250 µm, 50 units/phase, 50 MHz | 5.6382 | 33.74 | 74.20 | 14.33 | 0.250 | -0.017 | 0.012 / 0.007 | FAIL | device stress |
| 500 / 1250 µm, 50 units/phase, 100 MHz | 5.8426 | 16.75 | 63.08 | 19.87 | 0.250 | +0.018 | 0.006 / 0.016 | INCOMPLETE | eligible |
| 500 / 1250 µm, 100 units/phase, 25 MHz | 5.7076 | 61.24 | 78.47 | 13.24 | 0.500 | -0.043 | 0.008 / 0.005 | FAIL | device stress |
| 500 / 1250 µm, 100 units/phase, 50 MHz | 5.9231 | 27.63 | 70.01 | 17.20 | 0.500 | +0.002 | 0.011 / 0.012 | INCOMPLETE | eligible |
| 500 / 1250 µm, 100 units/phase, 100 MHz | 5.9942 | 14.19 | 55.56 | 24.96 | 0.500 | -0.000 | 0.028 / 0.028 | INCOMPLETE | eligible |
| 500 / 1250 µm, 150 units/phase, 25 MHz | 5.8845 | 52.93 | 76.78 | 14.55 | 0.750 | -0.000 | 0.002 / 0.002 | INCOMPLETE | eligible |
| 500 / 1250 µm, 150 units/phase, 50 MHz | 6.0120 | 23.39 | 65.53 | 19.58 | 0.750 | -0.008 | 0.002 / 0.003 | INCOMPLETE | eligible |
| 500 / 1250 µm, 150 units/phase, 100 MHz | 6.0361 | 13.23 | 49.80 | 29.40 | 0.750 | -0.000 | 0.001 / 0.001 | INCOMPLETE | eligible |
| 1000 / 2500 µm, 50 units/phase, 25 MHz | 5.1236 | 79.30 | 73.41 | 12.27 | 0.250 | -0.014 | 0.007 / 0.007 | INCOMPLETE | eligible |
| 1000 / 2500 µm, 50 units/phase, 50 MHz | 5.5431 | 42.01 | 67.87 | 16.23 | 0.250 | -0.004 | 0.018 / 0.018 | INCOMPLETE | eligible |
| 1000 / 2500 µm, 50 units/phase, 100 MHz | 5.7367 | 24.62 | 53.68 | 24.62 | 0.250 | -0.000 | 0.063 / 0.063 | INCOMPLETE | eligible |
| 1000 / 2500 µm, 100 units/phase, 25 MHz | 5.6578 | 74.22 | 74.42 | 14.34 | 0.500 | +0.000 | 0.007 / 0.008 | INCOMPLETE | eligible |
| 1000 / 2500 µm, 100 units/phase, 50 MHz | 5.8665 | 39.86 | 63.12 | 19.98 | 0.500 | -0.000 | 0.015 / 0.015 | INCOMPLETE | eligible |
| 1000 / 2500 µm, 100 units/phase, 100 MHz | 5.9544 | 24.28 | 46.92 | 31.30 | 0.500 | +0.005 | 0.044 / 0.032 | INCOMPLETE | eligible |
| 1000 / 2500 µm, 150 units/phase, 25 MHz | 5.8494 | 68.75 | 72.44 | 15.92 | 0.750 | +0.008 | 0.003 / 0.007 | INCOMPLETE | eligible |
| 1000 / 2500 µm, 150 units/phase, 50 MHz | 5.9840 | 36.91 | 58.95 | 22.84 | 0.750 | +0.000 | 0.011 / 0.011 | INCOMPLETE | eligible |
| 1000 / 2500 µm, 150 units/phase, 100 MHz | 6.0272 | 23.40 | 42.36 | 36.43 | 0.750 | +0.000 | 0.002 / 0.002 | INCOMPLETE | eligible |
| 1500 / 3750 µm, 50 units/phase, 25 MHz | 5.0689 | 82.66 | 71.00 | 12.80 | 0.250 | -0.007 | 0.009 / 0.009 | INCOMPLETE | eligible |
| 1500 / 3750 µm, 50 units/phase, 50 MHz | 5.4587 | 46.23 | 63.10 | 17.84 | 0.250 | -0.001 | 0.012 / 0.012 | INCOMPLETE | eligible |
| 1500 / 3750 µm, 50 units/phase, 100 MHz | 5.6363 | 29.59 | 47.56 | 28.50 | 0.250 | +0.063 | 0.002 / 0.021 | INCOMPLETE | eligible |
| 1500 / 3750 µm, 100 units/phase, 25 MHz | 5.6066 | 81.15 | 70.92 | 15.35 | 0.500 | -0.000 | 0.013 / 0.013 | INCOMPLETE | eligible |
| 1500 / 3750 µm, 100 units/phase, 50 MHz | 5.8029 | 47.37 | 57.76 | 22.49 | 0.500 | -0.001 | 0.022 / 0.023 | INCOMPLETE | eligible |
| 1500 / 3750 µm, 100 units/phase, 100 MHz | 5.8907 | 31.28 | 41.00 | 36.89 | 0.500 | +0.000 | 0.029 / 0.029 | INCOMPLETE | eligible |
| 1500 / 3750 µm, 150 units/phase, 25 MHz | 5.8072 | 78.02 | 68.64 | 17.20 | 0.750 | -0.071 | 0.016 / 0.009 | INCOMPLETE | eligible |
| 1500 / 3750 µm, 150 units/phase, 50 MHz | 5.9367 | 46.36 | 53.72 | 25.83 | 0.750 | -0.056 | 0.022 / 0.015 | INCOMPLETE | eligible |
| 1500 / 3750 µm, 150 units/phase, 100 MHz | 5.9850 | 32.00 | 36.98 | 42.94 | 0.750 | -0.072 | 0.006 / 0.017 | INCOMPLETE | eligible |

## Finalists and timestep sensitivity

Each finalist requests 135 PVT/MIM points and a half-step nominal repeat. Deltas are fine minus coarse. The peak is maximum absolute gate-to-source voltage.

- 500 / 1250 µm, 150 units/phase, 25 MHz. Corner screen: excluded.
  Lowest sampled output at load 5.4416 V, lowest efficiency 74.77%.
  Half-step deltas: +0.0402 percentage points, +0.002 mVpp, +0.539 mV peak |Vgs|.
- 1000 / 2500 µm, 100 units/phase, 25 MHz. Corner screen: excluded.
  Lowest sampled output at load 5.1709 V, lowest efficiency 71.92%.
  Half-step deltas: -0.0091 percentage points, -0.008 mVpp, +2.751 mV peak |Vgs|.

### Stress failures: 500 / 1250 µm, 150 units/phase, 25 MHz

Stress measured at 135/135 grid corners.

Grid corners with a published-bound violation: 47.

| Device | Pair | Failing grid points | Largest peak (V) | Corner point |
|---|---|---:|---:|---|
| xmn1 | vgs | 47 | 3.5687 | `n50_c150_f25_ss_125c_3.63v_cap_bcs` |
| xmn2 | vgs | 47 | 3.5687 | `n50_c150_f25_ss_125c_3.63v_cap_bcs` |

Half-step repeat `n50_c150_f25_tt_27c_3.30v_cap_typ_fine` has stress verdict `INCOMPLETE`.
No device pair broke a published bound in the repeat.

### Driver load for issue #6: 500 / 1250 µm, 150 units/phase, 25 MHz (measured finalist, not a proposed size)

| Nominal phase | Rail (V) | MHz | Average source (mA) | Loaded peak source / sink (mA) | Effective switched C (pF) |
|---|---:|---:|---:|---:|---:|
| iclk | 3.000 | 25 | 7.273 | 190.77 / 210.61 | 96.97 |
| iclkb | 3.000 | 25 | 7.273 | 190.77 / 210.61 | 96.97 |

Corner maxima use a rail of min(VIN, 3.0 V), so 2.97 to 3.0 V, at the same frequency. Transient peaks cover startup to shutdown.

| Phase | Largest value across corners | Value | Corner point |
|---|---|---:|---|
| iclk | average_source_a | 7.448 mA | `n50_c150_f25_ff_-40c_3.30v_cap_wcs` |
| iclk | transient_peak_source_a | 315.467 mA | `n50_c150_f25_ff_-40c_3.63v_cap_bcs` |
| iclk | transient_peak_sink_a | 293.068 mA | `n50_c150_f25_ff_-40c_3.63v_cap_bcs` |
| iclk | effective_switched_f | 99.957 pF | `n50_c150_f25_ff_-40c_2.97v_cap_wcs` |
| iclkb | average_source_a | 7.449 mA | `n50_c150_f25_ff_-40c_3.30v_cap_wcs` |
| iclkb | transient_peak_source_a | 317.752 mA | `n50_c150_f25_ff_-40c_3.63v_cap_bcs` |
| iclkb | transient_peak_sink_a | 293.308 mA | `n50_c150_f25_ff_-40c_3.63v_cap_bcs` |
| iclkb | effective_switched_f | 99.961 pF | `n50_c150_f25_ff_-40c_2.97v_cap_wcs` |

### Stress failures: 1000 / 2500 µm, 100 units/phase, 25 MHz

Stress measured at 135/135 grid corners.

Grid corners with a published-bound violation: 24.

| Device | Pair | Failing grid points | Largest peak (V) | Corner point |
|---|---|---:|---:|---|
| xmn1 | vgs | 24 | 3.4646 | `n100_c100_f25_ss_125c_3.63v_cap_bcs` |
| xmn2 | vgs | 24 | 3.4646 | `n100_c100_f25_ss_125c_3.63v_cap_bcs` |

Half-step repeat `n100_c100_f25_tt_27c_3.30v_cap_typ_fine` has stress verdict `INCOMPLETE`.
No device pair broke a published bound in the repeat.

### Driver load for issue #6: 1000 / 2500 µm, 100 units/phase, 25 MHz (measured finalist, not a proposed size)

| Nominal phase | Rail (V) | MHz | Average source (mA) | Loaded peak source / sink (mA) | Effective switched C (pF) |
|---|---:|---:|---:|---:|---:|
| iclk | 3.000 | 25 | 7.172 | 250.85 / 229.43 | 95.62 |
| iclkb | 3.000 | 25 | 7.171 | 250.99 / 228.40 | 95.62 |

Corner maxima use a rail of min(VIN, 3.0 V), so 2.97 to 3.0 V, at the same frequency. Transient peaks cover startup to shutdown.

| Phase | Largest value across corners | Value | Corner point |
|---|---|---:|---|
| iclk | average_source_a | 7.427 mA | `n100_c100_f25_ff_-40c_3.30v_cap_wcs` |
| iclk | transient_peak_source_a | 497.893 mA | `n100_c100_f25_ff_-40c_3.63v_cap_bcs` |
| iclk | transient_peak_sink_a | 438.891 mA | `n100_c100_f25_fs_-40c_3.63v_cap_bcs` |
| iclk | effective_switched_f | 99.721 pF | `n100_c100_f25_ff_-40c_2.97v_cap_wcs` |
| iclkb | average_source_a | 7.427 mA | `n100_c100_f25_ff_-40c_3.30v_cap_wcs` |
| iclkb | transient_peak_source_a | 494.182 mA | `n100_c100_f25_ff_-40c_3.63v_cap_bcs` |
| iclkb | transient_peak_sink_a | 437.405 mA | `n100_c100_f25_fs_-40c_3.63v_cap_bcs` |
| iclkb | effective_switched_f | 99.724 pF | `n100_c100_f25_ff_-40c_2.97v_cap_wcs` |

## Corner coverage

- `n50_c150_f25_cap_typ`: 45/45 grid points scored, 16 FAIL, 29 INCOMPLETE. 30 points contain OFF_TEMPERATURE device checks.
  Half-step repeat: INCOMPLETE.
- `n50_c150_f25_cap_bcs`: 45/45 grid points scored, 23 FAIL, 22 INCOMPLETE. 30 points contain OFF_TEMPERATURE device checks.
- `n50_c150_f25_cap_wcs`: 45/45 grid points scored, 8 FAIL, 37 INCOMPLETE. 30 points contain OFF_TEMPERATURE device checks.
- `n100_c100_f25_cap_typ`: 45/45 grid points scored, 7 FAIL, 38 INCOMPLETE. 30 points contain OFF_TEMPERATURE device checks.
  Half-step repeat: INCOMPLETE.
- `n100_c100_f25_cap_bcs`: 45/45 grid points scored, 15 FAIL, 30 INCOMPLETE. 30 points contain OFF_TEMPERATURE device checks.
- `n100_c100_f25_cap_wcs`: 45/45 grid points scored, 2 FAIL, 43 INCOMPLETE. 30 points contain OFF_TEMPERATURE device checks.

## Batch provenance

Deck, waveform and input hashes for each point are in [points.json](points.json).

| Request | Job ID | ngspice | klt client / runner | PDK | Worker PDK stamp | Report SHA-256 |
|---|---|---|---|---|---|---|
| `sweep` | `klt-sim-9d9d29f75d0f` | 47 | 0.10.16.dev541+ge96ed5910d8b / 0.10.9 | ihp-sg13g2 0.3.0 | `550613537fc4` (match) | `1a1c1cec265d3f5228550fb98e719fa5cab85f6e73e70436e09f9b6ddee12f54` |
| `n50_c150_f25_cap_typ` | `klt-sim-3457e1179ab7` | 47 | 0.10.17.dev216+g4ac442252d42 / 0.10.9 | ihp-sg13g2 0.3.0 | `550613537fc4` (match) | `d34584e681ff1222036e769bb505674c62eeff9225255da6434fd8e6c89d7514` |
| `n50_c150_f25_cap_bcs` | `klt-sim-225b2d36a500` | 47 | 0.10.17.dev216+g4ac442252d42 / 0.10.9 | ihp-sg13g2 0.3.0 | `550613537fc4` (match) | `635bef21b869addfa1c83b66cad43c91ac582d8753a501bf063c2e863aa872e3` |
| `n50_c150_f25_cap_wcs` | `klt-sim-e0dd2500b12c` | 47 | 0.10.17.dev216+g4ac442252d42 / 0.10.9 | ihp-sg13g2 0.3.0 | `550613537fc4` (match) | `033f6f1af94f17b0a9760b5dd8f96455a749b6a6b64d6d25b8ca3f6a1b51192f` |
| `n100_c100_f25_cap_typ` | `klt-sim-2cbed393fdfe` | 47 | 0.10.17.dev216+g4ac442252d42 / 0.10.9 | ihp-sg13g2 0.3.0 | `550613537fc4` (match) | `3fbd812e8da53bc17cd6425a65be4bb104b899640852ddabea155b365cfb0956` |
| `n100_c100_f25_cap_bcs` | `klt-sim-c7a2b48d9796` | 47 | 0.10.17.dev216+g4ac442252d42 / 0.10.9 | ihp-sg13g2 0.3.0 | `550613537fc4` (match) | `623e77070de87b431a950cfad16e993fea5b376854a4128679a979f0d279c680` |
| `n100_c100_f25_cap_wcs` | `klt-sim-ef4dfcd91c66` | 47 | 0.10.17.dev216+g4ac442252d42 / 0.10.9 | ihp-sg13g2 0.3.0 | `550613537fc4` (match) | `8c8ced11df7ada939e5df9bd76992d447e6e89fc6b151d6485c61778a3447673` |

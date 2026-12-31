"""Plot a nominal wave.dat from bench.py. Requires matplotlib and numpy."""

import argparse

import matplotlib.pyplot as plt
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wave")
    parser.add_argument("figure")
    args = parser.parse_args()
    with open(args.wave) as f:
        header = f.readline().split()
        cols = [header.index(n) for n in ("time", "v(out)", "v(vin)", "v(vdd)", "v(enable)", "i(vload)")]
        t, out, vin, rail, en, load = np.loadtxt(f, usecols=cols, unpack=True)
    t *= 1e6
    fig, (full, zoom, step) = plt.subplots(3, sharex=True, figsize=(9, 5.8), layout="constrained",
                                          height_ratios=[2.3, 1.5, 1])
    full.axhspan(4.8, 5.2, color="#e1f0df")
    for values, color, label in ((out, "#145d38", "VOUT"), (vin, "#5f6470", "VIN"),
                                 (en, "#b66215", "EN"), (rail, "#2568aa", "Clock rail")):
        full.plot(t, values, color=color, label=label, linewidth=1)
    full.set(ylabel="Voltage (V)", ylim=(-0.15, 5.5))
    full.legend(loc="lower center", ncol=4)
    zoom.plot(t, out, color="#145d38", linewidth=0.8)
    zoom.set(ylabel="VOUT (V)", ylim=(4.90, 5.08))
    step.plot(t, load * 1e3, color="#313e54")
    step.set(ylabel="Load (mA)", yticks=[0, 10], ylim=(-1, 12), xlabel="Time (µs)", xlim=(0, t[-1]))
    for axis in (full, zoom, step):
        axis.grid(axis="y", color="#dadada", linewidth=0.6)
    fig.savefig(args.figure, dpi=150)


if __name__ == "__main__":
    main()

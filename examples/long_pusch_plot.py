"""Figures and Markdown tables for docs/results-long-pusch.md.

    python examples/long_pusch_plot.py --lls results/long_pusch --out docs
"""

from __future__ import annotations

import argparse
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# categorical slots 1-5 of the reference palette, fixed order
C = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
TEXT, GRID = "#191919", "#e6e6e6"

KEY = ["1 slot, pos1", "Rep x2, pos1, chase", "Rep x2, pos1",
       "Rep x2, pos1, bundled", "Long 28, 3 DM-RS"]
REF = "Rep x2, pos1"


def load(d, name):
    p = os.path.join(d, name + ".json")
    return json.load(open(p)) if os.path.exists(p) else None


def style(ax):
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#999999")
    ax.tick_params(colors=TEXT, labelsize=9)


def bler_figure(d, out):
    fig, grid = plt.subplots(2, 3, figsize=(13, 8.2), sharey=True)
    for (ax, sp, mcs) in [(grid[i, j], sp, m) for i, m in enumerate((5, 9))
                          for j, sp in enumerate((3, 30, 120))]:
        r = load(d, f"mcs{mcs}_{sp}kmh")
        if r is None:
            continue
        by = {c["scheme"]: c for c in r["curves"]}
        for col, name in zip(C, KEY):
            c = by[name]
            y = [max(b, 1e-3) for b in c["bler"]]
            ax.semilogy(c["snr_db"], y, color=col, lw=2, marker="o", ms=4,
                        label=name)
        ax.axhline(0.1, color="#999999", lw=1, ls="--")
        ax.set_title(f"MCS {mcs} (TBS {r['tbs']}), {sp} km/h "
                     f"(f_D = {r['doppler_hz']:.0f} Hz)",
                     color=TEXT, fontsize=10)
        ax.set_xlabel("SNR per receive antenna (dB)", color=TEXT, fontsize=9)
        ax.set_ylim(1e-3, 1)
        style(ax)
    for ax in grid[:, 0]:
        ax.set_ylabel("BLER", color=TEXT, fontsize=9)
    grid[0, 0].legend(frameon=False, fontsize=8, loc="lower left")
    fig.suptitle("Fixed TBS on 10 PRB over two slots (QPSK, DFT-s-OFDM, "
                 "1T4R, TDL-C 300 ns, 3.5 GHz, 30 kHz)", color=TEXT, fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "long-pusch-bler.png"), dpi=150)


def gain_table(d, mcs):
    """Markdown: SNR at 10 % BLER per scheme and case, and gain over REF."""
    names = None
    cases = [(mcs, s) for s in ("3kmh_idealce", "3kmh", "30kmh", "120kmh")]
    head, rows = [], {}
    for m, s in cases:
        r = load(d, f"mcs{m}_{s}")
        if r is None:
            continue
        by = {c["scheme"]: c for c in r["curves"]}
        names = names or list(by)
        head.append(s.replace("kmh", " km/h").replace("_idealce", ", ideal CE"))
        ref = by[REF]["snr10"]
        for n in by:
            v = by[n]["snr10"]
            rows.setdefault(n, []).append(
                f"{v:.2f}" if n == REF else f"{v:.2f} ({ref - v:+.2f})")
    lines = ["| Scheme | " + " | ".join(head) + " |",
             "| --- |" + " --- |" * len(head)]
    for n in names or []:
        lines.append(f"| {n} | " + " | ".join(rows[n]) + " |")
    return "\n".join(lines)


def rate_table(d):
    r = load(d, "mcs5_3kmh")
    lines = ["| Scheme | DM-RS symbols / 28 | coded bits | effective code rate |",
             "| --- | --- | --- | --- |"]
    for c in r["curves"]:
        n = c["scheme"]
        nd = round(c["dmrs_overhead"] * (14 if not n.startswith("Long") else 28))
        tot = nd * (1 if n.startswith(("Long", "1 slot")) else 2)
        bits = round((r["tbs"] + 16) / c["code_rate"])
        lines.append(f"| {n} | {tot} | {bits} | {c['code_rate']:.3f} |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lls", default="results/long_pusch")
    ap.add_argument("--out", default="docs")
    a = ap.parse_args()
    bler_figure(a.lls, a.out)
    print(rate_table(a.lls))
    print()
    for m in (2, 5, 9):
        print(f"\nMCS {m}\n")
        print(gain_table(a.lls, m))


if __name__ == "__main__":
    main()

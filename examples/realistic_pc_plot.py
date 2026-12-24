"""Open-loop vs closed-loop power control against the UEs' pathloss error.

    python examples/realistic_pc_plot.py --results results --out docs/m7-pathloss-error.png
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

STD_DB = (0, 3, 6)
RUNS = {  # name: (color, files at 0, 3 and 6 dB)
    "Closed loop on received power": ("#257de0", ("m7_clp_pl0", "m7_clp_pl3", "m7_clp_pl6")),
    "Closed loop on SINR, 24 dB": ("#f47230", ("m6_cl24", "m7_cls_pl3", "m7_cls_pl6")),
    "Open loop": ("#00b894", ("m6_ol", "m7_ol_pl3", "m7_ol_pl6")),
}
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results")
    ap.add_argument("--out", default="docs/m7-pathloss-error.png")
    a = ap.parse_args()
    load = lambda n: json.loads((Path(a.results) / f"{n}.json").read_text())

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.2), dpi=200)
    panels = (("cell_se", "Cell spectral efficiency (bit/s/Hz)", (8, 11), "{:.2f}"),
              ("ue_se_p5", "5th percentile UE spectral efficiency (bit/s/Hz)", (0.2, 0.6), "{:.3f}"))
    for ax, (key, title, ylim, fmt) in zip(axes, panels):
        for name, (color, files) in RUNS.items():
            y = [load(f)[key] for f in files]
            ax.plot(STD_DB, y, color=color, lw=2, marker="o", ms=8, mec="white", mew=2,
                    solid_capstyle="round", label=name, clip_on=False, zorder=3)
            if name == "Open loop":
                ax.annotate(fmt.format(y[-1]), (STD_DB[-1], y[-1]), xytext=(0, -16),
                            textcoords="offset points", ha="center", color=INK,
                            bbox=dict(fc="white", ec="none", pad=1.5))
        ax.set_title(title, loc="left", fontsize=10, color=INK)
        ax.set_xlabel("Standard deviation of the UE pathloss error (dB)", color=MUTED)
        ax.set_xticks(STD_DB)
        ax.set_xlim(-0.3, 6.4)
        ax.set_ylim(*ylim)
        ax.grid(axis="y", color=GRID, lw=1)
        ax.set_axisbelow(True)
        ax.tick_params(colors=MUTED, length=0)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper left", ncol=3, frameon=False, bbox_to_anchor=(0.01, 1.0),
               labelcolor=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(a.out, facecolor="white")


if __name__ == "__main__":
    main()

"""Tables and figures of docs/results-tboms.md.

    python examples/tboms_plot.py --out docs
"""

from __future__ import annotations

import argparse
import glob
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from tboms_lls import required  # noqa: E402

FAMILY = {"Rep": ("PUSCH repetition", "#257de0"), "TBo": ("TBoMS (Rel-17)", "#f47230"),
          "Lon": ("Long PUSCH, 28 symbols", "#00b894")}
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
REF = "Rep x2, pos1"
ORDER = ["1 slot, pos1", "Rep x2, pos1", "Rep x2, pos0", "Rep x2, pos1, bundled",
         "Rep x2, pos0, bundled", "TBoMS x2, pos1", "TBoMS x2, pos0",
         "TBoMS x2, pos1, bundled", "TBoMS x2, pos0, bundled",
         "Long 28, 4 DM-RS", "Long 28, 3 DM-RS", "Long 28, 2 DM-RS"]
CASES = ("3kmh_idealce", "3kmh", "30kmh", "120kmh")


# --- link level ---------------------------------------------------------------

def curves_table(ref_dir, new_dir, mcs):
    """SNR at 10 % BLER of every scheme on the shared realisations."""
    cols = []
    for x in CASES:
        c = []
        for d in (ref_dir, new_dir):
            c += json.load(open(os.path.join(d, f"mcs{mcs}_{x}.json")))["curves"]
        cols.append({r["scheme"]: r["snr10"] for r in c})
    print(f"\nMCS {mcs}\n")
    print("| Scheme | " + " | ".join(x.replace("kmh", " km/h").replace("_idealce", ", ideal CE")
                                     for x in CASES) + " |")
    print("| --- |" + " --- |" * len(CASES))
    for n in ORDER:
        print(f"| {n} | " + " | ".join(
            f"{c[n]:.2f}" if n == REF else f"{c[n]:.2f} ({c[REF] - c[n]:+.2f})" for c in cols)
            + " |")


def load_paired(new_dir):
    out = {}
    for m in (2, 5, 9):
        for x in ("3kmh", "120kmh"):
            p = os.path.join(new_dir, f"paired_mcs{m}_{x}.json")
            if os.path.exists(p):
                r = json.load(open(p))
                out[m, x] = (r, *required(r))
    return out


def paired_gain(entry, a, b):
    """Gain of scheme a over b in dB and its 90 % interval."""
    r, s, boot = entry
    i, j = r["schemes"].index(a), r["schemes"].index(b)
    lo, hi = np.percentile(boot[:, j] - boot[:, i], [5, 95])
    return s[j] - s[i], lo, hi


def paired_table(pairs, contrasts):
    print("\n| Comparison | " + " | ".join(
        f"MCS {m}, {x.replace('kmh', ' km/h')}" for m, x in pairs) + " |")
    print("| --- |" + " --- |" * len(pairs))
    for label, a, b in contrasts:
        print(f"| {label} | " + " | ".join(
            "{:+.2f} ({:+.2f} to {:+.2f})".format(*paired_gain(e, a, b))
            for e in pairs.values()) + " |")


# --- system level -------------------------------------------------------------

def load_system(d):
    out = {}
    for p in glob.glob(os.path.join(d, "*.json")):
        r = json.load(open(p))
        t = np.array([x["ue_kbps"] for x in r["drops"]])
        cov = np.zeros(t.shape, bool)
        for i, x in enumerate(r["drops"]):
            cov[i, x["coverage_ue"]] = True
        tx = np.array([x["coverage_tx"] for x in r["drops"]], float)
        w = tx / tx.sum()
        g = {k: float(np.dot(w, [x[k] for x in r["drops"]])) for k in
             ("coverage_bler_first", "coverage_residual", "coverage_mean_tbs",
              "coverage_mean_rbs")}
        cell = np.array([x["cell_se"] * x["bandwidth_hz"] / 1e6 for x in r["drops"]])
        out[r["scheme"]] = dict(t=t, cov=cov, cell=cell, tx=tx, bler=np.array(
            [x["coverage_bler_first"] for x in r["drops"]]), **g)
    return {n: out[n] for n in ORDER if n in out}


def stat(r, what, i=slice(None)):
    if what == "cell":
        return r["cell"][i].mean()
    if what == "all5":
        return np.percentile(r["t"][i], 5)
    x = r["t"][i][r["cov"][i]]
    if what.startswith("<"):
        return 100 * np.mean(x < float(what[1:]))
    return x.mean() if what == "mean" else np.percentile(x, float(what))


def boot_change(runs, a, b, what, n_boot=4000):
    """Relative change of a statistic of scheme a against b (difference in
    points for outage shares) and its 90 % paired bootstrap over drops."""
    ra, rb = runs[a], runs[b]
    nd = ra["t"].shape[0]
    rng = np.random.default_rng(0)

    def f(i):
        x, y = stat(ra, what, i), stat(rb, what, i)
        return x - y if what.startswith("<") else 100 * (x / y - 1)

    draws = [f(rng.integers(0, nd, nd)) for _ in range(n_boot)]
    return f(np.arange(nd)), *np.percentile(draws, [5, 95])


def system_tables(runs):
    ref = runs[REF]
    print(f"\ndrops {ref['t'].shape[0]}, UEs {ref['t'].size}, coverage UEs "
          f"{ {n: int(r['cov'].sum()) for n, r in runs.items()} }")
    print("\n| Scheme | Cell throughput (Mbit/s) | Coverage UEs 5th pct (kbit/s) | 10th pct | "
          "median | below 10 kbit/s | below 50 kbit/s | bits per grant | first-tx BLER | "
          "residual BLER |")
    print("| --- |" + " --- |" * 9)
    for n, r in runs.items():
        print(f"| {n} | {stat(r, 'cell'):.2f} | {stat(r, '5'):.1f} | {stat(r, '10'):.1f} | "
              f"{stat(r, '50'):.0f} | {stat(r, '<10'):.1f} % | {stat(r, '<50'):.1f} % | "
              f"{r['coverage_mean_tbs']:.0f} | {r['coverage_bler_first']:.3f} | "
              f"{r['coverage_residual']:.4f} |")
    for base in (REF, "TBoMS x2, pos1, bundled"):
        if base not in runs:
            continue
        print(f"\nchange against {base}, 90 % interval\n")
        print("| Scheme | 5th pct | 10th pct | median | below 50 kbit/s (points) | cell |")
        print("| --- |" + " --- |" * 5)
        for n in runs:
            if n != base:
                print(f"| {n} | " + " | ".join(
                    "{:+.1f} ({:+.1f} to {:+.1f})".format(*boot_change(runs, n, base, w))
                    for w in ("5", "10", "50", "<50", "cell")) + " |")


# --- figures --------------------------------------------------------------------

def style(ax):
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#999999")
    ax.tick_params(colors=TEXT, labelsize=9, length=0)
    ax.grid(True, axis="x", color=GRID, lw=0.8)


def forest(ax, names, vals, xlabel, title):
    """One row per scheme: estimate and 90 % interval, coloured by family."""
    y = np.arange(len(names))[::-1]
    for yy, n, (v, lo, hi) in zip(y, names, vals):
        col = FAMILY[n[:3]][1]
        ax.plot([lo, hi], [yy, yy], color=col, lw=2, solid_capstyle="butt", zorder=2)
        ax.plot([lo, hi], [yy, yy], "|", color=col, ms=8, mew=1.5, zorder=2)
        ax.plot(v, yy, "o", color=col, ms=5, zorder=3)
    ax.axvline(0, color=MUTED, lw=1.2, zorder=1)
    ax.set_yticks(y, names)
    ax.set_ylim(-0.6, len(names) - 0.4)
    ax.set_xlabel(xlabel, color=TEXT, fontsize=9)
    ax.set_title(title, color=TEXT, fontsize=10, loc="left")
    style(ax)


def legend(fig, y=0.0):
    h = [plt.Line2D([], [], color=c, marker="o", ms=7, lw=2, label=n)
         for n, c in FAMILY.values()]
    fig.legend(handles=h, loc="lower center", ncol=3, frameon=False, fontsize=9,
               bbox_to_anchor=(0.5, y))


def link_figure(pairs, out):
    fig, ax = plt.subplots(2, 3, figsize=(12, 7), sharex=True, sharey=True)
    for (m, x), e in pairs.items():
        names = [n for n in e[0]["schemes"] if n != REF]
        forest(ax[("3kmh", "120kmh").index(x), (2, 5, 9).index(m)], names,
               [paired_gain(e, n, REF) for n in names],
               "gain over Rel-15 repetition (dB)" if x == "120kmh" else "",
               f"MCS {m} (TBS {e[0]['tbs']}), {x.replace('kmh', ' km/h')}")
    legend(fig)
    fig.tight_layout(rect=(0, 0.045, 1, 1))
    fig.savefig(os.path.join(out, "tboms-link-gain.png"), dpi=150)


def system_figure(runs, out):
    names = [n for n in runs if n != REF and not n.startswith("1 slot")]
    fig, ax = plt.subplots(1, 3, figsize=(13, 4.6), sharey=True)
    for a, what, lab, ttl in (
            (ax[0], "5", "change against Rel-15 repetition (%)", "5th-percentile throughput"),
            (ax[1], "10", "change against Rel-15 repetition (%)", "10th-percentile throughput"),
            (ax[2], "<50", "change against Rel-15 repetition (points)",
             "Share of UEs below 50 kbit/s")):
        forest(a, names, [boot_change(runs, n, REF, what) for n in names], lab, ttl)
    legend(fig)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(os.path.join(out, "tboms-system-gain.png"), dpi=150)


CONTRASTS = [
    ("TBoMS pos1 vs repetition pos1 (coding only)", "TBoMS x2, pos1", REF),
    ("TBoMS pos1 bundled vs repetition pos1 bundled (coding only)", "TBoMS x2, pos1, bundled",
     "Rep x2, pos1, bundled"),
    ("TBoMS pos0 bundled vs repetition pos0 bundled (coding only)", "TBoMS x2, pos0, bundled",
     "Rep x2, pos0, bundled"),
    ("TBoMS pos1: bundled vs not (joint estimation)", "TBoMS x2, pos1, bundled",
     "TBoMS x2, pos1"),
    ("Long 4 DM-RS vs TBoMS pos1 bundled (interleaver)", "Long 28, 4 DM-RS",
     "TBoMS x2, pos1, bundled"),
    ("Long 2 DM-RS vs TBoMS pos0 bundled (DM-RS position)", "Long 28, 2 DM-RS",
     "TBoMS x2, pos0, bundled"),
    ("Long 3 DM-RS vs TBoMS pos1 bundled (DM-RS density)", "Long 28, 3 DM-RS",
     "TBoMS x2, pos1, bundled"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="results/long_pusch")
    ap.add_argument("--dir", default="results/tboms")
    ap.add_argument("--out", default="docs")
    a = ap.parse_args()
    for m in (2, 5, 9):
        curves_table(a.ref, a.dir, m)
    pairs = load_paired(a.dir)
    if pairs:
        paired_table(pairs, [(n, n, REF) for n in next(iter(pairs.values()))[0]["schemes"]
                             if n != REF])
        paired_table(pairs, CONTRASTS)
        link_figure(pairs, a.out)
    sysdir = os.path.join(a.dir, "system")
    if os.path.isdir(sysdir):
        runs = load_system(sysdir)
        system_tables(runs)
        system_figure(runs, a.out)


if __name__ == "__main__":
    main()

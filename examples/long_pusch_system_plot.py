"""Tables and figure of the system-level long PUSCH / repetition runs.

    python examples/long_pusch_system_plot.py --dir results/long_pusch/system --out docs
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

BW = 51 * 12 * 30e3            # occupied bandwidth the SE is normalised to
C = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
TEXT, GRID = "#191919", "#e6e6e6"
KEY = ["1 slot, pos1", "Rep x2, pos1, chase", "Rep x2, pos1",
       "Rep x2, pos1, bundled", "Long 28, 3 DM-RS"]
ORDER = ["1 slot, pos1", "Rep x2, pos1", "Rep x2, pos1, chase",
         "Rep x2, pos1, bundled", "Rep x2, pos0, bundled",
         "Long 28, 4 DM-RS", "Long 28, 3 DM-RS", "Long 28, 2 DM-RS"]


UE_PER_DROP = 570


def load(dirs):
    """Runs per scheme; runs of the same scheme in several directories
    (different seeds, so different drops) are merged."""
    out = {}
    for d in dirs:
        for p in glob.glob(os.path.join(d, "*.json")):
            r = json.load(open(p))
            n = r["scheme"]
            if n not in out:
                out[n] = r
                continue
            o = out[n]
            w0, w1 = o["drops"], r["drops"]
            for k in ("cell_se", "coverage_bler_first", "coverage_residual",
                      "coverage_mean_tbs", "coverage_mean_rbs"):
                o[k] = (o[k] * w0 + r[k] * w1) / (w0 + w1)
            o["ue_se"] = o["ue_se"] + r["ue_se"]
            o["coverage_ue"] = o["coverage_ue"] + r["coverage_ue"]
            o["drops"] = w0 + w1
    return {n: r for n, r in out.items()
            if r["drops"] == max(x["drops"] for x in out.values())}


def bootstrap_gain(runs, n, ref="Rep x2, pos1", pct=5, b=2000, seed=0):
    """Paired bootstrap over drops: 90 % interval of the relative change of
    the coverage-UE throughput percentile ``pct`` of scheme ``n`` vs ``ref``."""
    rng = np.random.default_rng(seed)
    a, r = runs[n], runs[ref]
    nd = a["drops"]
    ta = np.array(a["ue_se"]).reshape(nd, -1)
    tr = np.array(r["ue_se"]).reshape(nd, -1)
    ca = np.array(a["coverage_ue"], bool).reshape(nd, -1)
    cr = np.array(r["coverage_ue"], bool).reshape(nd, -1)
    g = []
    for _ in range(b):
        i = rng.integers(0, nd, nd)
        g.append(np.percentile(ta[i][ca[i]], pct) / np.percentile(tr[i][cr[i]], pct) - 1)
    return np.percentile(g, [5, 95])


def table(runs):
    ref = runs.get("Rep x2, pos1")
    lines = ["| Scheme | Cell throughput (Mbit/s) | All UEs 5th pct (kbit/s) | "
             "Coverage UEs 5th pct | 10th pct | median | TBS per grant (bits) | "
             "first-tx BLER | residual BLER |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for n in ORDER:
        if n not in runs:
            continue
        r = runs[n]
        t = np.array(r["ue_se"]) * BW / 1e3
        cu = np.array(r["coverage_ue"], bool)
        tc = t[cu]

        def pct(x, p, base=None):
            v = np.percentile(x, p)
            if base is None or n == "Rep x2, pos1":
                return f"{v:.0f}"
            return f"{v:.0f} ({100 * (v / base - 1):+.0f} %)"

        rt = np.array(ref["ue_se"]) * BW / 1e3 if ref else None
        rc = rt[np.array(ref["coverage_ue"], bool)] if ref else None
        lines.append(
            f"| {n} | {r['cell_se'] * BW / 1e6:.2f} | "
            f"{pct(t, 5, np.percentile(rt, 5) if ref else None)} | "
            f"{pct(tc, 5, np.percentile(rc, 5) if ref else None)} | "
            f"{pct(tc, 10, np.percentile(rc, 10) if ref else None)} | "
            f"{pct(tc, 50, np.percentile(rc, 50) if ref else None)} | "
            f"{r['coverage_mean_tbs']:.0f} | "
            f"{r['coverage_bler_first']:.3f} | {r['coverage_residual']:.4f} |")
    return "\n".join(lines)


def cdf_figure(runs, out):
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    for col, n in zip(C, KEY):
        if n not in runs:
            continue
        r = runs[n]
        t = np.sort(np.array(r["ue_se"])[np.array(r["coverage_ue"], bool)] * BW / 1e3)
        ax.plot(t, np.arange(1, t.size + 1) / t.size, color=col, lw=2, label=n)
    ax.set_xscale("log")
    ax.set_ylim(0, 0.5)
    ax.set_xlim(1, 2000)
    ax.set_xlabel("UE throughput (kbit/s), coverage-mode UEs", color=TEXT, fontsize=9)
    ax.set_ylabel("CDF", color=TEXT, fontsize=9)
    ax.set_title("Lower half of the throughput CDF of the UEs in coverage mode",
                 color=TEXT, fontsize=10)
    ax.grid(True, color=GRID, lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=TEXT, labelsize=9)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "long-pusch-system-cdf.png"), dpi=150)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", nargs="+", default=["results/long_pusch/system"])
    ap.add_argument("--out", default="docs")
    a = ap.parse_args()
    runs = load(a.dir)
    print(f"drops: {next(iter(runs.values()))['drops']}")
    print(table(runs))
    print()
    for n in ORDER:
        if n in runs and n != "Rep x2, pos1" and "Rep x2, pos1" in runs:
            for p in (5, 10, 50):
                lo, hi = bootstrap_gain(runs, n, pct=p)
                print(f"{n:24s} p{p}: 90 % interval {100 * lo:+.0f} % .. {100 * hi:+.0f} %")
    cdf_figure(runs, a.out)
    r = next(iter(runs.values()))
    cu = np.array(r["coverage_ue"], bool)
    print(f"\nUEs: {cu.size}, in coverage mode: {cu.mean():.3f}, "
          f"mean TBS {r.get('coverage_mean_tbs', 0):.0f}, RBs {r.get('coverage_mean_rbs', 0):.1f}")
    for n in ORDER:
        if n in runs:
            print(n, "TBS", round(runs[n]["coverage_mean_tbs"]),
                  "RB", round(runs[n]["coverage_mean_rbs"], 1),
                  "IoT", round(runs[n]["iot_db_p50"], 1))


if __name__ == "__main__":
    main()

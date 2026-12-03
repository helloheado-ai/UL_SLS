"""M1 results: uplink coupling loss, UE Tx power, UL geometry and IoT.

    python examples/ul_geometry.py --drops 20 --jobs 4 [--plot docs/m1-geometry.png]

Prints a Markdown table per preset and (P0, alpha) setting, the content of
docs/results-m1.md.
"""

from __future__ import annotations

import argparse

import numpy as np
from nrsls.metrics.kpi import percentiles

from ulsls import PUSCHPowerControl, get_ul_preset
from ulsls.engine.geometry import run_ul_large_scale

PRESETS = ("du-a", "system")
PC_SETS = ((-86.0, 0.9), (-80.0, 0.8), (-100.0, 1.0), (-60.0, 0.6))


def row(stats):
    g = percentiles(stats.geometry_db)
    p = percentiles(stats.tx_power_dbm)
    return (f"{g['p5']:.1f} | {g['p50']:.1f} | {g['p95']:.1f} | "
            f"{p['p5']:.1f} | {p['p50']:.1f} | {100 * stats.power_limited.mean():.0f} | "
            f"{np.median(stats.iot_db):.1f} | {np.percentile(stats.iot_db, 95):.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--drops", type=int, default=20)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--plot", default=None)
    a = ap.parse_args()

    curves = {}
    for preset in PRESETS:
        print(f"\n### {preset}\n")
        base = get_ul_preset(preset)
        cl = None
        print("| P0 (dBm) | alpha | UL geometry p5 / p50 / p95 (dB) | | | "
              "P_tx p5 / p50 (dBm) | | power limited (%) | IoT median / p95 (dB) | |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for p0, alpha in PC_SETS:
            cfg = get_ul_preset(preset, pusch_pc=PUSCHPowerControl(p0_dbm=p0, alpha=alpha))
            s = run_ul_large_scale(cfg, a.drops, seed=a.seed, n_jobs=a.jobs)
            cl = s.coupling_loss_db
            curves[(preset, p0, alpha)] = s
            print(f"| {p0:g} | {alpha:g} | {row(s)} |")
        c = percentiles(cl)
        dlg = percentiles(curves[(preset, *PC_SETS[0])].dl_geometry_db)
        print(f"\n{base.base.name}: {len(cl)} UEs; coupling loss p5 / p50 / p95 "
              f"{c['p5']:.1f} / {c['p50']:.1f} / {c['p95']:.1f} dB; DL geometry "
              f"p5 / p50 / p95 {dlg['p5']:.1f} / {dlg['p50']:.1f} / {dlg['p95']:.1f} dB; "
              f"RBs per UE (median) {np.median(curves[(preset, *PC_SETS[0])].m_rb):g} "
              f"of {base.n_rb}")

    if a.plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from nrsls.metrics.kpi import ecdf
        from nrsls.plots.cdf import INK_2, LINE_PT, SERIES, style_axes

        fig, axes = plt.subplots(1, 2, figsize=(10, 4), dpi=130)
        for ax, preset in zip(axes, PRESETS):
            for k, (p0, alpha) in enumerate(PC_SETS):
                x, y = ecdf(curves[(preset, p0, alpha)].geometry_db)
                ax.plot(x, y, color=SERIES[k], lw=LINE_PT,
                        label=f"P0 {p0:g} dBm, α {alpha:g}")
            x, y = ecdf(curves[(preset, *PC_SETS[0])].dl_geometry_db)
            ax.plot(x, y, color=INK_2, lw=LINE_PT, ls="--", label="DL geometry")
            style_axes(ax)
            ax.set_title(get_ul_preset(preset).base.name, fontsize=10)
            ax.set_xlabel("Geometry (dB)")
            ax.set_ylabel("CDF")
        axes[0].legend(fontsize=8, frameon=False, loc="lower right")
        fig.tight_layout()
        fig.savefig(a.plot)
        print(f"\nplot: {a.plot}")


if __name__ == "__main__":
    main()

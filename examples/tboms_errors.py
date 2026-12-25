"""Tables and figure of docs/results-tboms-errors.md: do the coverage gains of
TBoMS and the long PUSCH survive estimation errors?

    python examples/tboms_errors.py --out docs
    python examples/tboms_errors.py --model      # why: UE power, receiver and SRS errors

Every setting holds the same schemes on the same drops, so a gain is paired over
schemes and a change of a gain is paired over settings as well: the bootstrap
draws the drops once for both.
"""

from __future__ import annotations

import argparse
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from tboms_plot import FAMILY, MUTED, REF, TEXT, legend, load_system, stat, style  # noqa: E402

SETTINGS = (("no errors", "system"), ("3 dB + DM-RS", "system_err3"),
            ("6 dB + DM-RS", "system_err6"))
SCHEMES = ("Rep x2, pos1, bundled", "TBoMS x2, pos1", "TBoMS x2, pos1, bundled",
           "Long 28, 4 DM-RS")
BUNDLED = "Rep x2, pos1, bundled"
CONTRASTS = [(n, REF) for n in SCHEMES] + [
    ("TBoMS x2, pos1, bundled", BUNDLED), ("Long 28, 4 DM-RS", BUNDLED),
    ("Long 28, 4 DM-RS", "TBoMS x2, pos1, bundled")]
KPIS = (("5", "5th pct (%)"), ("10", "10th pct (%)"), ("50", "median (%)"),
        ("<50", "below 50 kbit/s (points)"), ("cell", "cell throughput (%)"))


N_BOOT = 4000


def fixed_ues(runs, mask):
    """The runs with their statistics on one set of UEs, ``mask`` (drop, UE)."""
    return {n: {**r, "cov": mask} for n, r in runs.items()}


def draws(r):
    """{KPI: value on all drops, then on every bootstrap draw of the drops}.
    The draws are the same for every run, so any comparison of them is paired."""
    nd = r["t"].shape[0]
    rng = np.random.default_rng(0)
    out = np.empty((N_BOOT + 1, len(KPIS)))
    for k in range(N_BOOT + 1):
        i = rng.integers(0, nd, nd) if k else np.arange(nd)
        x = r["t"][i][r["cov"][i]]
        out[k] = *np.percentile(x, (5, 10, 50)), 100 * np.mean(x < 50), r["cell"][i].mean()
    return dict(zip([w for w, _ in KPIS], out.T))


def change(a, b, what):
    """Change of a KPI from draws b to draws a: %, or points for shares."""
    return a[what] - b[what] if what.startswith("<") else 100 * (a[what] / b[what] - 1)


def interval(x):
    return x[0], *np.percentile(x[1:], [5, 95])


def fmt(v, digits=1):
    return "{0:+.{3}f} ({1:+.{3}f} to {2:+.{3}f})".format(*v, digits)


def level_table(data):
    print("\n| Setting | Scheme | UEs in coverage mode | 5th pct (kbit/s) | 10th pct | median | "
          "below 50 kbit/s | bits per grant | first-tx BLER | residual BLER | "
          "cell (Mbit/s) |")
    print("| --- | --- |" + " --- |" * 9)
    for label, runs in data.items():
        for n, r in runs.items():
            print(f"| {label} | {n} | {100 * r['cov'].mean():.1f} % | {stat(r, '5'):.1f} | "
                  f"{stat(r, '10'):.1f} | {stat(r, '50'):.0f} | {stat(r, '<50'):.1f} % | "
                  f"{r['coverage_mean_tbs']:.0f} | {r['coverage_bler_first']:.3f} | "
                  f"{r['coverage_residual']:.4f} | {stat(r, 'cell'):.2f} |")


def gain_tables(boot):
    base = next(iter(boot))
    for what, title in KPIS:
        print(f"\n{title}\n\n| Comparison | " + " | ".join(boot) + " | " + " | ".join(
            f"change, {x}" for x in boot if x != base) + " |")
        print("| --- |" + " --- |" * (2 * len(boot) - 1))
        for a, b in CONTRASTS:
            g = {x: change(r[a], r[b], what) for x, r in boot.items()}
            print(f"| {a} vs {b} | " + " | ".join(
                [fmt(interval(v)) for v in g.values()]
                + [fmt(interval(v - g[base])) for x, v in g.items() if x != base]) + " |")


def cost_table(boot):
    """What the errors cost each scheme."""
    base = next(iter(boot))
    print("\n| Setting | Scheme | " + " | ".join(t for _, t in KPIS) + " |")
    print("| --- | --- |" + " --- |" * len(KPIS))
    for x, runs in boot.items():
        if x != base:
            for n, r in runs.items():
                print(f"| {x} | {n} | " + " | ".join(
                    fmt(interval(change(r, boot[base][n], w))) for w, _ in KPIS) + " |")


def probe_table(dirname, base="no errors", err="3 dB + DM-RS"):
    """The least-squares SRS probe against the error runs without it, on the
    probe's drops and on one set of UEs."""
    probe = load_system(os.path.join(dirname, "system_srs_probe"))
    if not probe:
        return
    sets = {x: load_system(os.path.join(dirname, d)) for x, d in SETTINGS if x in (base, err)}
    nd = next(iter(probe.values()))["t"].shape[0]
    mask = sets[base][REF]["cov"][:nd]
    print(f"\n## Least-squares SRS on top, {nd} drops, the same {int(mask.sum())} UEs\n")
    print("| SRS | Scheme | coverage-mode grants | first-tx BLER | 5th pct (kbit/s) | 10th pct | "
          "median | below 50 kbit/s | cell (Mbit/s) |")
    print("| --- | --- |" + " --- |" * 7)
    for label, runs in (("ideal", sets[err]), ("least squares", probe)):
        for n in probe:
            r = runs[n]
            w = r["tx"][:nd]
            x = r["t"][:nd][mask]
            print(f"| {label} | {n} | {w.sum():.0f} | {np.dot(w, r['bler'][:nd]) / w.sum():.3f} | "
                  + " | ".join(f"{v:.1f}" for v in np.percentile(x, (5, 10, 50)))
                  + f" | {100 * np.mean(x < 50):.1f} % | {r['cell'][:nd].mean():.2f} |")


# --- why: where the errors can reach a coverage-mode UE ----------------------------

def power_table(ref, n_rb=4, drops=8):
    """Share of UEs at P_CMAX and transmit power on ``n_rb`` RBs (a typical
    coverage grant) against the pathloss error, open loop."""
    from dataclasses import replace

    from long_pusch_system import scenario
    from ulsls import PUSCHPowerControl
    from ulsls.engine.drop import generate_ul_drop
    from ulsls.engine.geometry import pc_pathloss_db
    from ulsls.power.pusch_pc import pusch_power_dbm

    cfg = scenario()
    p = {std: [] for std in (0.0, 3.0, 6.0)}
    for d in range(drops):
        for std in p:
            c = replace(cfg, pusch_pc=PUSCHPowerControl(pl_error_std_db=std))
            x = generate_ul_drop(c, np.random.default_rng([1 + d // 4, d % 4]))
            p[std].append(pusch_power_dbm(c.pusch_pc, c.ue_max_power_dbm, n_rb,
                                          c.base.carrier.mu, pc_pathloss_db(x)))
    cov = ref["cov"][:drops].ravel()
    print(f"\n{n_rb} RBs, {drops} drops, {cov.sum()} coverage-mode UEs of {cov.size}\n")
    print("| Pathloss error (dB) | UEs | at P_CMAX | mean power (dBm) | "
          "more than 1 dB below the error-free power |")
    print("| --- | --- | --- | --- | --- |")
    p = {std: np.concatenate(x) for std, x in p.items()}
    for std, x in p.items():
        for name, m in (("coverage mode", cov), ("others", ~cov)):
            print(f"| {std:.0f} | {name} | {100 * np.mean(x[m] >= cfg.ue_max_power_dbm):.1f} % | "
                  f"{x[m].mean():.1f} | {100 * np.mean(x[m] < p[0.0][m] - 1):.1f} % |")


def receiver_table(n=4000, n_rx=4, n_rb=4):
    """SINR loss (dB) of a one-layer TB in white noise from each error model."""
    from ulsls.engine.coverage import CoverageLink
    from ulsls.phy.dmrs import (complex_normal, estimated_sinr, lmmse_estimate,
                                sample_covariance)

    rng = np.random.default_rng(0)
    eye = np.eye(n_rx, dtype=complex)[None]
    links = [CoverageLink(x, n_rx, 30e3, 3.5e9) for x in (REF, "TBoMS x2, pos1, bundled")]
    print("\n| SINR (dB) | coverage abstraction, Rel-15 repetition | coverage abstraction, "
          "bundled | engine's DM-RS channel model | covariance estimate |")
    print("| --- | --- | --- | --- | --- |")
    for s_db in (-14, -10, -6, -3):
        s = 10 ** (s_db / 10)
        ideal, ce, cov = [], [], []
        for _ in range(n):
            g = np.sqrt(s / n_rx) * complex_normal(rng, (1, n_rx, 1))
            ghat, var = lmmse_estimate(g, 48.0, rng)
            r = sample_covariance(eye, eye, np.zeros(1, int), np.array([n_rb * 23.5]), 0.01, rng)
            ideal.append(np.sum(np.abs(g) ** 2))
            ce.append(estimated_sinr(g, ghat, np.array([1 + var]))[0, 0])
            cov.append(estimated_sinr(g, g, np.ones(1), r_hat_w=r)[0, 0])
        lls = [np.mean([x for *_, x in c.symbol_sinr(np.array([s]), np.ones(1), 0, 3.0)])
               for c in links]
        print(f"| {s_db} | " + " | ".join(
            f"{x:.1f}" for x in [10 * np.log10(s / v) for v in lls]
            + [10 * np.log10(np.mean(ideal) / np.mean(v)) for v in (ce, cov)]) + " |")


def srs_table(n=100000, n_rx=4, n_rb=4, srs_rb=51, comb=4, rb_step=2):
    """SINR on one RBG that the gNB reads from one least-squares SRS of a UE at
    P_CMAX, as in the slot loop: noise bias removed, clipped at zero."""
    rng = np.random.default_rng(0)

    def cn(shape):
        return (rng.standard_normal(shape) + 1j * rng.standard_normal(shape)) / np.sqrt(2)

    # error variance per channel point, PUSCH power per RE on n_rb RBs = 1
    var = 1 / (12 * n_rb / (srs_rb * 12 / comb) * 12 / comb * rb_step)
    print(f"\nLeast-squares SRS over {srs_rb} RBs, grant of {n_rb} RBs\n")
    print("| true SINR (dB) | median estimate (dB) | above -3 dB |\n| --- | --- | --- |")
    for s_db in (-14, -10, -6, -3):
        g = np.sqrt(10 ** (s_db / 10) / n_rx) * np.repeat(cn((n, 1, n_rx)), 4 // rb_step, 1)
        p = np.sum(np.abs(g + np.sqrt(var) * cn(g.shape)) ** 2, axis=-1) - n_rx * var
        eff = 2 ** np.log2(1 + np.maximum(p, 0)).mean(axis=-1) - 1
        print(f"| {s_db} | {10 * np.log10(np.median(eff)):.1f} | "
              f"{100 * np.mean(eff > 10 ** -0.3):.0f} % |")


def figure(boot, out):
    panels = (("5", "change against Rel-15 repetition (%)", "5th-percentile throughput"),
              ("10", "change against Rel-15 repetition (%)", "10th-percentile throughput"),
              ("<50", "change against Rel-15 repetition (points)",
               "Share of UEs below 50 kbit/s"))
    marks = ("o", "s", "^")
    step = len(boot) + 1.6
    fig, ax = plt.subplots(1, 3, figsize=(13, 5.4), sharey=True)
    ticks, labels = [], []
    for i, n in enumerate(SCHEMES):
        top = -i * step
        ticks.append(top + 0.9)
        labels.append(n)
        for j, (label, runs) in enumerate(boot.items()):
            y = top - j
            ticks.append(y)
            labels.append(label)
            for a, (what, _, _) in zip(ax, panels):
                v, lo, hi = interval(change(runs[n], runs[REF], what))
                col = FAMILY[n[:3]][1]
                a.plot([lo, hi], [y, y], color=col, lw=2, solid_capstyle="butt", zorder=2)
                a.plot(v, y, marks[j], color=col, ms=8, mec="white", mew=1, zorder=3)
    for a, (_, lab, ttl) in zip(ax, panels):
        a.axvline(0, color=MUTED, lw=1.2, zorder=1)
        a.set_ylim(-(len(SCHEMES) * step) + 1.0, 1.4)
        a.set_xlabel(lab, color=TEXT, fontsize=9)
        a.set_title(ttl, color=TEXT, fontsize=10, loc="left")
        style(a)
    ax[0].set_yticks(ticks, labels)
    for t in ax[0].get_yticklabels():
        if t.get_text() in SCHEMES:
            t.set_fontweight("bold")
    legend(fig)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(os.path.join(out, "tboms-errors-gain.png"), dpi=150)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="results/tboms")
    ap.add_argument("--out", default="docs")
    ap.add_argument("--model", action="store_true", help="only the model tables")
    a = ap.parse_args()
    data = {}
    for label, d in SETTINGS:
        runs = load_system(os.path.join(a.dir, d))
        if runs:
            data[label] = {n: runs[n] for n in (REF, *SCHEMES)}
    if a.model:
        power_table(data["no errors"][REF])
        receiver_table()
        srs_table()
        return
    print("drops", {x: r[REF]["t"].shape[0] for x, r in data.items()})
    print("\n## Coverage-mode UEs of each run")
    level_table(data)
    boot = {x: {n: draws(r) for n, r in runs.items()} for x, runs in data.items()}
    gain_tables(boot)
    figure(boot, a.out)
    # one set of UEs for every setting: in coverage mode without errors
    mask = data["no errors"][REF]["cov"]
    print(f"\n## The same {int(mask.sum())} UEs in every setting")
    boot = {x: {n: draws(r) for n, r in fixed_ues(runs, mask).items()}
            for x, runs in data.items()}
    gain_tables(boot)
    print("\n## Cost of the errors, same UEs")
    cost_table(boot)
    probe_table(a.dir)


if __name__ == "__main__":
    main()

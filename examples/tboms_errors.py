"""Tables and figure of docs/results-tboms-errors.md: do the coverage gains of
TBoMS and the long PUSCH survive estimation errors?

    python examples/tboms_errors.py --out docs
    python examples/tboms_errors.py --srs        # with an estimated SRS
    python examples/tboms_errors.py --srs-cost   # and with its symbols taken from the PUSCH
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
# with the 3 dB setting: how the gNB sees the UEs
SRS_SETTINGS = (("ideal", "system_err3"), ("one wideband symbol, raw", "system_srs_ls"),
                ("one wideband symbol, noise-aware", "system_srs_lmmse"),
                ("4 hopping symbols, raw", "system_srs_hop_ls"),
                ("4 hopping symbols, noise-aware", "system_srs_hop_lmmse"))
# the last of them with its symbols taken from the PUSCH
COST_SETTINGS = (("SRS costs nothing", "system_srs_hop_lmmse"),
                 ("NR: both slots shortened", "system_srs_cost_same"),
                 ("only the SRS slot shortened", "system_srs_cost_per_slot"))
SCHEMES = ("Rep x2, pos1, bundled", "TBoMS x2, pos1", "TBoMS x2, pos1, bundled",
           "Long 28, 4 DM-RS")
BUNDLED = "Rep x2, pos1, bundled"
CONTRASTS = [(n, REF) for n in SCHEMES] + [
    ("TBoMS x2, pos1, bundled", BUNDLED), ("Long 28, 4 DM-RS", BUNDLED),
    ("Long 28, 4 DM-RS", "TBoMS x2, pos1, bundled")]
KPIS = (("5", "5th pct (%)"), ("10", "10th pct (%)"), ("50", "median (%)"),
        ("<50", "below 50 kbit/s (points)"), ("cell", "cell throughput (%)"))


PANELS = (("5", "change against Rel-15 repetition (%)", "5th-percentile throughput"),
          ("10", "change against Rel-15 repetition (%)", "10th-percentile throughput"),
          ("<50", "change against Rel-15 repetition (points)",
           "Share of UEs below 50 kbit/s"))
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
    if what.startswith("<"):
        return a[what] - b[what]
    with np.errstate(divide="ignore", invalid="ignore"):       # a percentile can be 0
        return 100 * (a[what] / b[what] - 1)


def interval(x):
    return x[0], *np.percentile(x[1:], [5, 95])


def fmt(v, digits=1):
    if not np.all(np.isfinite(v)):
        return "undefined"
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


def srs_tables(dirname, settings=SRS_SETTINGS):
    """The gain with the SRS set-ups of ``settings``, on one set of UEs."""
    mask = load_system(os.path.join(dirname, "system"))[REF]["cov"]
    data = {x: load_system(os.path.join(dirname, d)) for x, d in settings}
    if settings is COST_SETTINGS:              # a long PUSCH has one allocation anyway
        same, own = (data[x] for x, _ in COST_SETTINGS[1:])
        own.update({n: r for n, r in same.items() if n.startswith("Long")})
    data = {x: {n: r[n] for n in (REF, *SCHEMES) if n in r} for x, r in data.items() if r}
    print(f"\n## SRS set-ups, 3 dB + DM-RS errors, the same {int(mask.sum())} UEs, drops",
          {x: r[REF]["t"].shape[0] for x, r in data.items()})
    print("\n| SRS | Scheme | coverage-mode grants | edge UEs never in coverage mode | "
          "bits per grant | first-tx BLER | 5th pct (kbit/s) | 10th pct | median | "
          "below 50 kbit/s | cell (Mbit/s) |")
    print("| --- | --- |" + " --- |" * 9)
    for label, runs in data.items():
        for n, r in runs.items():
            x = r["t"][mask]
            print(f"| {label} | {n} | {r['tx'].sum():.0f} | "
                  f"{100 * np.mean(~r['cov'][mask]):.0f} % | "
                  f"{r['coverage_mean_tbs']:.0f} | {r['coverage_bler_first']:.3f} | "
                  + " | ".join(f"{v:.1f}" for v in np.percentile(x, (5, 10, 50)))
                  + f" | {100 * np.mean(x < 50):.1f} % | {r['cell'].mean():.2f} |")
    boot = {x: {n: draws(r) for n, r in fixed_ues(runs, mask).items()}
            for x, runs in data.items()}
    print("\n| SRS | Comparison | " + " | ".join(t for _, t in KPIS) + " |")
    print("| --- | --- |" + " --- |" * len(KPIS))
    for x, b in boot.items():
        for n, m in CONTRASTS:
            if n in b and m in b:
                print(f"| {x} | {n} vs {m} | " + " | ".join(
                    fmt(interval(change(b[n], b[m], w))) for w, _ in KPIS) + " |")
    return boot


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


def srs_table(n=100000, n_rx=4, n_rb=4, bwp_rb=51, comb=4, rb_step=2):
    """SINR on one RBG that the gNB reads from the SRS of a UE at P_CMAX, as in
    the slot loop.  Raw: noise bias removed, clipped at zero.  Noise-aware
    (engine/srs.py): with the level the gNB has after many occasions."""
    rng = np.random.default_rng(0)
    points = 4 // rb_step

    def cn(shape):
        return (rng.standard_normal(shape) + 1j * rng.standard_normal(shape)) / np.sqrt(2)

    setups = [(x, rb, aware) for aware in (False, True)
              for x, rb in (("wideband", bwp_rb), ("4-RB hops", 4))]
    print(f"\nEstimated SINR of one RBG, grant of {n_rb} RBs: median (share above -3 dB)\n")
    print("| true SINR (dB) | " + " | ".join(
        f"{x}, {'noise-aware' if aware else 'raw'}" for x, _, aware in setups) + " |")
    print("| --- |" + " --- |" * len(setups))
    for s_db in (-14, -10, -6, -3):
        q = 10 ** (s_db / 10) / n_rx
        g = np.sqrt(q) * np.repeat(cn((n, 1, n_rx)), points, 1)
        cells = []
        for _, srs_rb, aware in setups:
            # noise per channel point; PUSCH power per RE on n_rb RBs = 1
            var = 1 / (12 * n_rb / (srs_rb * 12 / comb) * 12 / comb * rb_step)
            e2 = np.sum(np.abs(g + np.sqrt(var) * cn(g.shape)) ** 2, axis=-1)
            if aware:
                size = n_rx * (srs_rb // rb_step)            # samples per occasion
                lvl = max(q, var / np.sqrt(19 * size))     # 19 occasions at forget 0.1
                w = lvl / (lvl + var)
                p = w ** 2 * e2 + n_rx * w * var
            else:
                p = np.maximum(e2 - n_rx * var, 0)
            eff = 2 ** np.log2(1 + p).mean(axis=-1) - 1
            cells.append(f"{10 * np.log10(np.median(eff)):.1f} "
                         f"({100 * np.mean(eff > 10 ** -0.3):.0f} %)")
        print(f"| {s_db} | " + " | ".join(cells) + " |")


def figure(boot, out):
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
            for a, (what, _, _) in zip(ax, PANELS):
                v, lo, hi = interval(change(runs[n], runs[REF], what))
                col = FAMILY[n[:3]][1]
                a.plot([lo, hi], [y, y], color=col, lw=2, solid_capstyle="butt", zorder=2)
                a.plot(v, y, marks[j], color=col, ms=8, mec="white", mew=1, zorder=3)
    for a, (_, lab, ttl) in zip(ax, PANELS):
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


def srs_figure(boot, path):
    """Bundled TBoMS and the long PUSCH against Rel-15 repetition per SRS set-up."""
    names = ("TBoMS x2, pos1, bundled", "Long 28, 4 DM-RS")
    rows = [(x, n) for x in boot for n in names if n in boot[x]]
    y, ys = 0.0, []
    for i, (x, _) in enumerate(rows):
        y -= 1.0 if i and rows[i - 1][0] == x else 1.7
        ys.append(y)
    fig, ax = plt.subplots(1, 3, figsize=(13, 1.3 + 0.7 * len(boot)), sharey=True)
    for a, (what, lab, ttl) in zip(ax, PANELS):
        for (x, n), y in zip(rows, ys):
            v, lo, hi = interval(change(boot[x][n], boot[x][REF], what))
            col = FAMILY[n[:3]][1]
            a.plot([lo, hi], [y, y], color=col, lw=2, solid_capstyle="butt", zorder=2)
            a.plot(v, y, "o", color=col, ms=8, mec="white", mew=1, zorder=3)
        a.axvline(0, color=MUTED, lw=1.2, zorder=1)
        a.set_ylim(min(ys) - 0.8, max(ys) + 0.8)
        a.set_xlabel(lab, color=TEXT, fontsize=9)
        a.set_title(ttl, color=TEXT, fontsize=10, loc="left")
        style(a)
    ax[0].set_yticks([np.mean([y for (z, _), y in zip(rows, ys) if z == x]) for x in boot],
                     list(boot))
    fig.legend(handles=[plt.Line2D([], [], color=FAMILY[n[:3]][1], marker="o", ms=7, lw=2,
                                   label=n) for n in names],
               loc="lower center", ncol=2, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0.288 / fig.get_figheight(), 1, 1))
    fig.savefig(path, dpi=150)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="results/tboms")
    ap.add_argument("--out", default="docs")
    ap.add_argument("--model", action="store_true", help="only the model tables")
    ap.add_argument("--srs", action="store_true", help="only the SRS set-ups")
    ap.add_argument("--srs-cost", action="store_true",
                    help="only the runs with the SRS symbols taken from the PUSCH")
    a = ap.parse_args()
    if a.srs:
        srs_figure(srs_tables(a.dir), os.path.join(a.out, "tboms-srs-gain.png"))
        return
    if a.srs_cost:
        boot = srs_tables(a.dir, COST_SETTINGS)
        gain_tables(boot)
        cost_table(boot)
        srs_figure(boot, os.path.join(a.out, "tboms-srs-cost.png"))
        return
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


if __name__ == "__main__":
    main()

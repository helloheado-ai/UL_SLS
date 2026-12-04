"""Map the long-PUSCH / repetition link curves onto the SLS cell edge.

    python examples/long_pusch_sls.py --lls results/long_pusch --drops 20 \
        --out results/long_pusch/sls_mapping.json --plot docs/long-pusch

UL large scale of the ``system`` preset (UMa, 3.5 GHz, 30 kHz SCS, ISD
500 m, 80 % indoor), full load with open-loop power control (P0 -86 dBm,
alpha 0.9) as in M1.  Every UE is then looked at as the cell-edge UE under
study: it transmits at P_CMAX = 23 dBm on 10 PRB, and its SINR per RE and
receive port is

    SINR = (23 - 10 log10 10) + CG_serving - (N_RB (+) I_RB of its cell)

with I_RB the full-load interference per RB of its serving cell (noise-
limited: I = 0).  The edge throughput is the mean over UEs whose full-load
SINR lies in [-12, -2] dB, the band where the two-slot schemes decide
coverage (below it every scheme fails, above it every scheme decodes).  The link curve of each scheme gives the BLER at that
SINR (the interference is treated as Gaussian noise), hence the share of
UEs in coverage (BLER <= 10 %) and the throughput TBS (1 - BLER) / 1 ms.
The link-level maximum coupling loss is

    MCL = P_CMAX - (-174 + 10 log10(10 PRB * 12 * 30 kHz) + NF + SNR_10%).
"""

from __future__ import annotations

import argparse
import glob
import json
import os

import numpy as np
from nrsls.link.link_budget import db2lin, lin2db

from ulsls import get_ul_preset
from ulsls.engine.drop import generate_ul_drop
from ulsls.engine.geometry import ul_geometry

N_PRB = 10
P_MAX = 23.0


def sls_sinr(n_drops, seed=1, preset="system"):
    cfg = get_ul_preset(preset)
    sinr, snr, cl = [], [], []
    for i in range(n_drops):
        d = generate_ul_drop(cfg, np.random.default_rng([seed, i]))
        g = ul_geometry(d)
        s = P_MAX - 10 * np.log10(N_PRB) + d.serving_coupling_gain_db
        i_rb = db2lin(g.interference_dbm[d.serving_cell])
        n_rb = db2lin(d.noise_dbm_per_rb)
        sinr.append(s - lin2db(i_rb + n_rb))
        snr.append(s - d.noise_dbm_per_rb)
        cl.append(d.coupling_loss_db)
    return (np.concatenate(sinr), np.concatenate(snr), np.concatenate(cl),
            cfg.gnb_noise_figure_db)


def bler_at(curve, x):
    """Log-linear interpolation of a BLER curve: 1 below its grid, its last
    point above it; points with no error count as BLER 0."""
    s = np.asarray(curve["snr_db"])
    p = np.clip(np.asarray(curve["bler"]), 1e-4, 1.0)
    out = 10 ** np.interp(x, s, np.log10(p), left=0.0, right=np.log10(p[-1]))
    out[out <= 1.0001e-4] = 0.0
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lls", default="results/long_pusch")
    ap.add_argument("--drops", type=int, default=20)
    ap.add_argument("--cases", default="mcs5_3kmh,mcs5_30kmh,mcs5_120kmh,"
                    "mcs2_3kmh,mcs9_3kmh")
    ap.add_argument("--out", default="results/long_pusch/sls_mapping.json")
    a = ap.parse_args()

    sinr, snr, cl, nf = sls_sinr(a.drops)
    noise_re = -174 + 10 * np.log10(N_PRB * 12 * 30e3) + nf
    res = dict(n_ue=int(sinr.size), drops=a.drops, n_prb=N_PRB,
               sinr_pct={p: float(np.percentile(sinr, p)) for p in (5, 10, 50)},
               snr_pct={p: float(np.percentile(snr, p)) for p in (5, 10, 50)},
               cl_pct={p: float(np.percentile(cl, p)) for p in (50, 90, 95)},
               cases={})
    # cell-edge band where two-slot schemes decide coverage
    edge = (sinr >= -12.0) & (sinr <= -2.0)
    res["edge_band_share"] = float(edge.mean())
    for name in a.cases.split(","):
        path = os.path.join(a.lls, name + ".json")
        if not os.path.exists(path):
            continue
        lls = json.load(open(path))
        tbs = lls["tbs"]
        rows = []
        for c in lls["curves"]:
            two_slot = not c["scheme"].startswith("1 slot")
            # 1 slot: one TB per slot, two TBs in the same 1 ms
            k = 1 if two_slot else 2
            row = dict(scheme=c["scheme"], snr10=c["snr10"],
                       mcl_db=P_MAX - (noise_re + c["snr10"]))
            for tag, x in (("full_load", sinr), ("noise_limited", snr)):
                b = bler_at(c, x)
                thr = k * tbs * (1 - b) / 1e-3 / 1e3        # kbit/s
                row[tag] = dict(
                    coverage=float(np.mean(b <= 0.1)),
                    mean_tput_edge_kbps=float(thr[edge].mean()),
                    tput_p5_kbps=float(np.percentile(thr, 5)))
            rows.append(row)
        res["cases"][name] = dict(tbs=tbs, rows=rows)
        print(f"\n{name} (TBS {tbs})")
        for r in rows:
            print(f"  {r['scheme']:24s} SNR10 {r['snr10']:6.2f}  MCL "
                  f"{r['mcl_db']:6.1f}  cov full {100*r['full_load']['coverage']:5.1f}%"
                  f"  edge tput {r['full_load']['mean_tput_edge_kbps']:7.1f} kbps"
                  f"  cov NL {100*r['noise_limited']['coverage']:5.1f}%")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("sinr_pct", "snr_pct", "cl_pct")}))


if __name__ == "__main__":
    main()

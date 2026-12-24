"""Validate the MIB link-to-system abstraction against the bit-true link
simulator: for each scheme, the BLER the abstraction predicts from every
realisation's bit SINRs vs the BLER the LDPC decoder measures, on the same
realisations.

    python examples/long_pusch_l2s_validation.py --n-tb 400 \
        --out results/long_pusch/l2s_validation.json

``--lls`` names the directory with the BLER curves (their SNR grids and
schemes): ``results/tboms`` validates the TBoMS schemes.
"""

from __future__ import annotations

import argparse
import json
import os

import numpy as np

from ulsls.lls.long_pusch import (L2S_CE_WEIGHTS, BlerCurve, LinkConfig,
                                  simulate_bler, standard_schemes, tbs_for_mcs)

CASES = [("mcs2_3kmh", 2, 3.0, False), ("mcs2_120kmh", 2, 120.0, False),
         ("mcs5_3kmh", 5, 3.0, False), ("mcs5_120kmh", 5, 120.0, False),
         ("mcs9_3kmh", 9, 3.0, False), ("mcs9_120kmh", 9, 120.0, False)]


def snr_at(snr, bler, target=0.1):
    return BlerCurve("", np.asarray(snr), np.asarray(bler), None, 0, 0, 0
                     ).required_snr_db(target)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lls", default="results/long_pusch")
    ap.add_argument("--n-tb", type=int, default=400)
    ap.add_argument("--out", default="results/long_pusch/l2s_validation.json")
    ap.add_argument("--only", default=None, help="comma-separated case names")
    a = ap.parse_args()
    by = {s.name: s for s in standard_schemes()}
    res = {}
    for name, mcs, speed, ideal in CASES:
        if a.only and name not in a.only.split(","):
            continue
        ref = json.load(open(os.path.join(a.lls, name + ".json")))
        grids = [c["snr_db"] for c in ref["curves"]]
        schemes = [by[c["scheme"]] for c in ref["curves"]]
        cfg = LinkConfig(tbs=tbs_for_mcs(10, mcs), speed_kmh=speed, ideal_ce=ideal)
        curves = simulate_bler(cfg, schemes, grids, a.n_tb, seed=11, predict=True)
        rows = []
        for c in curves:
            sim = snr_at(c.snr_db, c.bler)
            pred = [snr_at(c.snr_db, p) for p in c.extra["l2s_bler"]]
            rows.append(dict(scheme=c.scheme, snr_db=c.snr_db.tolist(),
                             bler=c.bler.tolist(), l2s=c.extra["l2s_bler"].tolist(),
                             ce_weights=list(L2S_CE_WEIGHTS),
                             snr10_sim=sim, snr10_l2s=pred))
        res[name] = rows
        print(name)
        for r in rows:
            err = " ".join(f"{p - r['snr10_sim']:+.2f}" for p in r["snr10_l2s"])
            print(f"  {r['scheme']:24s} sim {r['snr10_sim']:6.2f}  L2S error "
                  f"(kappa {L2S_CE_WEIGHTS}) {err}", flush=True)
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()

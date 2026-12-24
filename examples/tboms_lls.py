"""TBoMS vs long PUSCH vs PUSCH repetition over two slots: link level.

    python examples/tboms_lls.py curves     # BLER curves of the TBoMS schemes
    python examples/tboms_lls.py paired     # required SNR with paired intervals

``curves`` adds the four TBoMS schemes to the 12 cases of
``examples/long_pusch_lls.py`` on the channel and noise realisations that
study used: it replays its random stream (drawing and dropping the data bits
of the ten earlier schemes), so the new curves compare with the stored ones
(``results/long_pusch/*.json``) under common random numbers.

``paired`` is a new run on other realisations (seed 2) with more TBs at three
SNR points around 10 % BLER.  It gives the difference in required SNR between
schemes with a 90 % bootstrap interval over blocks of 50 TBs, the same
blocks for every scheme.
"""

from __future__ import annotations

import argparse
import json
import os
import time

import numpy as np

from ulsls.lls.long_pusch import (BlerCurve, LinkConfig, auto_grids, channel_batch,
                                  scheme_code, simulate_point, standard_schemes, tbs_for_mcs)

BATCH = 200                       # of examples/long_pusch_lls.py
PAIRED = ("Rep x2, pos1", "Rep x2, pos1, bundled", "Rep x2, pos0, bundled",
          "TBoMS x2, pos1", "TBoMS x2, pos1, bundled", "TBoMS x2, pos0, bundled",
          "Long 28, 4 DM-RS", "Long 28, 3 DM-RS", "Long 28, 2 DM-RS")


def draw(cfg, rng, b):
    h, ch = channel_batch(cfg, 28, rng, b)
    noise = (rng.standard_normal(h.shape) + 1j * rng.standard_normal(h.shape)) / np.sqrt(2)
    return h, ch, noise


def link_config(case, tbs):
    return LinkConfig(n_prb=10, tbs=tbs, speed_kmh=case["speed_kmh"],
                      ideal_ce=case["ideal_ce"])


def curves(ref_dir, out_dir, only):
    by = {s.name: s for s in standard_schemes()}
    new = [s for s in standard_schemes() if s.tboms]
    for name in [f"mcs{m}_{x}" for m in (5, 2, 9)
                 for x in ("3kmh", "30kmh", "120kmh", "3kmh_idealce")]:
        path = os.path.join(out_dir, name + ".json")
        if os.path.exists(path) or (only and name not in only):
            continue
        ref = json.load(open(os.path.join(ref_dir, name + ".json")))
        cfg = link_config(ref["case"], ref["tbs"])
        t0 = time.time()
        grids = auto_grids(cfg, new, np.arange(-16.0, 4.01, 1.0))
        rng = np.random.default_rng(ref["seed"])
        bits = np.random.default_rng([ref["seed"], 1])
        err = [np.zeros(len(g), int) for g in grids]
        done = 0
        while done < ref["n_tb"]:
            b = min(BATCH, ref["n_tb"] - done)
            h, ch, noise = draw(cfg, rng, b)
            for c in ref["curves"]:               # the earlier schemes' data bits
                for _ in c["snr_db"]:
                    for ds in by[c["scheme"]].data_symbols():
                        rng.integers(0, 2, size=(b, len(ds), cfg.n_sc, 2))
            for e, add in zip(err, simulate_point(cfg, new, grids, h, ch, noise, bits)):
                e += add
            done += b
        rows = []
        for s, g, e in zip(new, grids, err):
            cp, e_slot, _ = scheme_code(cfg, s)
            c = BlerCurve(s.name, np.array(g), e / done, None,
                          cp.k_prime / (e_slot * s.n_occasions), s.dmrs_overhead, cp.zc)
            rows.append(dict(scheme=s.name, snr_db=list(map(float, g)), bler=c.bler.tolist(),
                             code_rate=c.code_rate, dmrs_overhead=c.dmrs_overhead, zc=c.zc,
                             snr10=c.required_snr_db(0.1), snr01=c.required_snr_db(0.01)))
        res = {k: v for k, v in ref.items() if k not in ("curves", "seconds")}
        res.update(seconds=time.time() - t0, curves=rows)
        json.dump(res, open(path, "w"), indent=1)
        print(name, f"{res['seconds']:.0f} s", flush=True)
        for r in rows:
            print(f"  {r['scheme']:24s} SNR@10%={r['snr10']:6.2f} dB", flush=True)


def snr_at_10(grid, bler):
    """SNR at 10 % BLER from a straight line through log10 BLER."""
    a, b = np.polyfit(grid, np.log10(np.maximum(bler, 1e-4)), 1)
    return (-1.0 - b) / a


def paired(ref_dir, tb_dir, out_dir, n_tb, only, block=50, step=0.4, seed=2):
    by = {s.name: s for s in standard_schemes()}
    sch = [by[n] for n in PAIRED]
    for name in [f"mcs{m}_{x}" for m in (5, 2, 9) for x in ("3kmh", "120kmh")]:
        path = os.path.join(out_dir, f"paired_{name}.json")
        if os.path.exists(path) or (only and name not in only):
            continue
        ref = json.load(open(os.path.join(ref_dir, name + ".json")))
        add = json.load(open(os.path.join(tb_dir, name + ".json")))
        s10 = {c["scheme"]: c["snr10"] for c in ref["curves"] + add["curves"]}
        cfg = link_config(ref["case"], ref["tbs"])
        grids = [[round(s10[n], 1) + d for d in (-step, 0.0, step)] for n in PAIRED]
        rng, bits = np.random.default_rng(seed), np.random.default_rng([seed, 1])
        t0 = time.time()
        err = []                                  # (block, scheme, SNR point)
        for _ in range(n_tb // block):
            h, ch, noise = draw(cfg, rng, block)
            err.append(simulate_point(cfg, sch, grids, h, ch, noise, bits))
        err = np.array(err)
        res = dict(case=ref["case"], tbs=ref["tbs"], n_tb=n_tb, seed=seed, block=block,
                   seconds=time.time() - t0, schemes=list(PAIRED), snr_db=grids,
                   errors=err.tolist())
        json.dump(res, open(path, "w"))
        print(name, f"{res['seconds']:.0f} s", flush=True)
        for n, s in zip(PAIRED, required(res)[0]):
            print(f"  {n:24s} SNR@10%={s:6.2f} dB", flush=True)


def required(res, n_boot=2000):
    """(SNR at 10 % BLER per scheme, its (n_boot, schemes) bootstrap draws)."""
    err, grids = np.array(res["errors"]), res["snr_db"]
    nb, ns, _ = err.shape

    def fit(e):
        return np.array([snr_at_10(grids[i], e[i] / (nb * res["block"])) for i in range(ns)])

    rng = np.random.default_rng(0)
    return fit(err.sum(0)), np.array([fit(err[rng.integers(0, nb, nb)].sum(0))
                                      for _ in range(n_boot)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("curves", "paired"))
    ap.add_argument("--ref", default="results/long_pusch")
    ap.add_argument("--out", default="results/tboms")
    ap.add_argument("--n-tb", type=int, default=5000, help="TBs per SNR point (paired)")
    ap.add_argument("--only", default=None, help="comma-separated case names")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    only = a.only.split(",") if a.only else None
    if a.mode == "curves":
        curves(a.ref, a.out, only)
    else:
        paired(a.ref, a.out, a.out, a.n_tb, only)


if __name__ == "__main__":
    main()

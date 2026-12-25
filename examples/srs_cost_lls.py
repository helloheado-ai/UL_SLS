"""Link level: what a two-slot PUSCH loses when one of its slots ends with SRS.

    python examples/srs_cost_lls.py --jobs 4      # results/tboms/srs_cost_lls.json
    python examples/srs_cost_lls.py --table       # the table of the write-up

The same transport block is sent with each scheme in full slots, with 4 SRS symbols
at the end of the second slot and with 4 at the end of the first (between the two
slots, which also ends the DM-RS bundling).  Repetition and TBoMS use 10 symbols in
both slots then, as in NR; the long PUSCH loses the 4 symbols only.  The formats
share the channel and the noise.  Next to the bit-true decoder, the BLER that the
link abstraction of the system simulator predicts on the same realisations.
"""

from __future__ import annotations

import argparse
import json
import time
from multiprocessing import get_context

import numpy as np

from tboms_lls import draw, required, snr_at_10
from ulsls.lls.long_pusch import (L2S_CE_WEIGHTS, LinkConfig, shorten_for_srs,
                                  simulate_point, standard_schemes, tbs_for_mcs)

SCHEMES = ("Rep x2, pos1", "Rep x2, pos1, bundled", "TBoMS x2, pos1, bundled",
           "Long 28, 4 DM-RS")
LOST = ((0, 0), (0, 4), (4, 0))
BLOCK = 50
STEP = 0.4
WEIGHTS = [L2S_CE_WEIGHTS.index(w) for w in (1.5, 2.0)]        # the system's 1.75


def formats():
    by = {s.name: s for s in standard_schemes()}
    return [shorten_for_srs(by[n], x) for n in SCHEMES for x in LOST]


def chunk(job):
    """(errors, predicted errors) of some blocks, each (block, format, SNR point)."""
    cfg, grids, seed, n_blocks = job
    sch, rng = formats(), np.random.default_rng(seed)
    err, pred = [], []
    for _ in range(n_blocks):
        h, ch, noise = draw(cfg, rng, BLOCK)
        p = [np.zeros((len(L2S_CE_WEIGHTS), len(g))) for g in grids]
        err.append(simulate_point(cfg, sch, grids, h, ch, noise, rng, p))
        pred.append([x[WEIGHTS].mean(axis=0) for x in p])
    return np.array(err), np.array(pred)


def run(cfg, n_tb, seed, pool):
    n = len(formats())

    def batch(grids, blocks, key):
        jobs = [(cfg, grids, [seed, key, i], 4) for i in range(max(blocks // 4, 1))]
        out = pool.map(chunk, jobs, chunksize=1)
        return [np.concatenate(x) for x in zip(*out)]

    # pilot on a common grid, then three points around 10 % BLER
    coarse = list(np.arange(-12.0, -1.9, 1.0))
    p = batch([coarse] * n, 8, 0)[0].mean(axis=0) / BLOCK
    mid = []
    for b in p:
        i = int(np.argmax(b < 0.1))
        near = [i - 1, i]
        mid.append(round(snr_at_10(np.array(coarse)[near], b[near]), 1))
    grids = [[m + d for d in (-STEP, 0.0, STEP)] for m in mid]
    err, pred = batch(grids, n_tb // BLOCK, 1)
    return dict(n_tb=int(err.shape[0] * BLOCK), block=BLOCK, snr_db=grids,
                schemes=[s for s in SCHEMES for _ in LOST],
                lost=[list(x) for _ in SCHEMES for x in LOST],
                errors=err.tolist(), l2s=np.round(pred, 3).tolist())


def table(path):
    for name, res in json.load(open(path)).items():
        s10, boot = required(res)
        l2s = [snr_at_10(g, b / res["n_tb"])
               for g, b in zip(res["snr_db"], np.array(res["l2s"]).sum(axis=0))]
        ref = [(s, [0, 0]) for s in res["schemes"]]
        key = list(zip(res["schemes"], res["lost"]))
        print(f"\n{name}: TBS {res['tbs']}, {res['n_tb']} TBs per point\n")
        print("| Scheme | SRS symbols at the end of slot 1, slot 2 | SNR at 10 % BLER (dB) | "
              "loss to full slots (dB) | gain over Rel-15 repetition, same SRS (dB) | "
              "link abstraction minus decoder (dB) |\n| --- |" + " --- |" * 5)
        for i, (s, lost) in enumerate(key):
            a, b = key.index(ref[i]), key.index((SCHEMES[0], lost))
            cells = []
            for sign, j in ((1, a), (-1, b)):
                d = sign * (boot[:, i] - boot[:, j])
                cells.append("" if i == j else "{:+.2f} ({:+.2f} to {:+.2f})".format(
                    sign * (s10[i] - s10[j]), *np.percentile(d, [5, 95])))
            print(f"| {s} | {lost[0]}, {lost[1]} | {s10[i]:.2f} | " + " | ".join(cells)
                  + f" | {l2s[i] - s10[i]:+.2f} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-tb", type=int, default=5000)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--mcs", default="2,5", help="one-slot MCS (table 1) that gives the TBS")
    ap.add_argument("--out", default="results/tboms/srs_cost_lls.json")
    ap.add_argument("--table", action="store_true")
    a = ap.parse_args()
    if a.table:
        return table(a.out)
    res = {}
    with get_context("spawn").Pool(a.jobs) as pool:
        for mcs in map(int, a.mcs.split(",")):
            t0 = time.time()
            tbs = tbs_for_mcs(10, mcs)
            res[f"mcs{mcs}_3kmh"] = dict(tbs=tbs, **run(
                LinkConfig(n_prb=10, tbs=tbs, speed_kmh=3.0), a.n_tb, 4 + mcs, pool))
            print(f"MCS {mcs}: {time.time() - t0:.0f} s", flush=True)
    with open(a.out, "w") as fh:
        json.dump(res, fh)
    table(a.out)


if __name__ == "__main__":
    main()

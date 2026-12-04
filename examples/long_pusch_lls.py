"""Long PUSCH (28 symbols) vs PUSCH repetition over two slots: link-level
BLER campaign.

    python examples/long_pusch_lls.py --out results/long_pusch --n-tb 1000

Each case fixes the TBS from a one-slot PUSCH (12 data symbols, 10 PRB) at
MCS 2 / 5 / 9 of MCS table 1 (QPSK, R = 0.19 / 0.37 / 0.66), then sends that
TB over two slots with every scheme of ``standard_schemes``.  Results go to
one JSON file per case.
"""

from __future__ import annotations

import argparse
import json
import os
import time

import numpy as np

from ulsls.lls.long_pusch import (LinkConfig, auto_grids, simulate_bler,
                                  standard_schemes, tbs_for_mcs)


def cases():
    out = []
    for mcs in (5, 2, 9):
        for speed in (3.0, 30.0, 120.0):
            out.append(dict(name=f"mcs{mcs}_{int(speed)}kmh", mcs=mcs,
                            speed_kmh=speed, ideal_ce=False))
        out.append(dict(name=f"mcs{mcs}_3kmh_idealce", mcs=mcs, speed_kmh=3.0,
                        ideal_ce=True))
    return out


def run_case(case, n_tb, out_dir, seed):
    path = os.path.join(out_dir, case["name"] + ".json")
    if os.path.exists(path):
        print("skip", path)
        return
    tbs = tbs_for_mcs(10, case["mcs"])
    cfg = LinkConfig(n_prb=10, tbs=tbs, speed_kmh=case["speed_kmh"],
                     ideal_ce=case["ideal_ce"])
    schemes = standard_schemes()
    t0 = time.time()
    grids = auto_grids(cfg, schemes, np.arange(-16.0, 4.01, 1.0))
    curves = simulate_bler(cfg, schemes, grids, n_tb, seed=seed)
    res = dict(case=case, tbs=tbs, n_prb=cfg.n_prb, n_rx=cfg.n_rx,
               tdl=f"{cfg.tdl} {cfg.delay_spread_ns:.0f} ns",
               carrier_ghz=cfg.carrier_hz / 1e9, scs_khz=cfg.scs_khz,
               doppler_hz=cfg.doppler_hz, waveform=cfg.waveform,
               n_tb=n_tb, seed=seed, seconds=time.time() - t0,
               curves=[dict(scheme=c.scheme, snr_db=c.snr_db.tolist(),
                            bler=c.bler.tolist(), code_rate=c.code_rate,
                            dmrs_overhead=c.dmrs_overhead, zc=c.zc,
                            snr10=c.required_snr_db(0.1),
                            snr01=c.required_snr_db(0.01))
                       for c in curves])
    with open(path, "w") as fh:
        json.dump(res, fh, indent=1)
    print(case["name"], f"TBS {tbs}", f"{res['seconds']:.0f} s")
    for c in res["curves"]:
        print(f"  {c['scheme']:24s} R={c['code_rate']:.3f} "
              f"SNR@10%={c['snr10']:6.2f} dB  SNR@1%={c['snr01']:6.2f} dB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/long_pusch")
    ap.add_argument("--n-tb", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--only", default=None, help="comma-separated case names")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for case in cases():
        if a.only and case["name"] not in a.only.split(","):
            continue
        run_case(case, a.n_tb, a.out, a.seed)


if __name__ == "__main__":
    main()

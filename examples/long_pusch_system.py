"""System-level evaluation: long PUSCH vs PUSCH repetition for cell-edge UEs.

    python examples/long_pusch_system.py --drops 4 --jobs 4 --slots 400 \
        --out results/long_pusch/system

Multi-cell UMa (19 sites x 3 cells, ISD 500 m, 80 % indoor, wrap-around),
3.5 GHz, 20 MHz at 30 kHz (51 PRB), 10 UEs per cell, full buffer.
gNB: 4 receive ports (2 columns x 2 polarisations of 8-element vertical
sub-arrays); UE: 1 transmit port, 23 dBm, open-loop power control
(P0 -86 dBm, alpha 0.9).  The slot loop schedules with the power-aware PF
scheduler, computes MMSE-IRC SINRs against the UEs actually scheduled in
the other cells, and re-draws the fast fading every slot.

A UE whose predicted SINR on a grant is below ``--threshold`` dB uses the
coverage scheme of the run (``ulsls.engine.coverage``); the others use a
normal one-slot PUSCH.  Every run sees the same drops and the same random
streams, so the runs differ only in what the coverage-mode UEs send.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import replace

import numpy as np
from nrdlsim.config import CarrierConfig
from nrsls.config.scenario import BSAntennaConfig, UEAntenna

from ulsls import get_ul_preset
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer

SCHEMES = ("1 slot, pos1", "Rep x2, pos1", "Rep x2, pos1, chase",
           "Rep x2, pos1, bundled", "Rep x2, pos0, bundled",
           "Long 28, 4 DM-RS", "Long 28, 3 DM-RS", "Long 28, 2 DM-RS")


def scenario(n_rb: int = 51, ue_per_cell: int = 10):
    ant = BSAntennaConfig(M=8, N=2, P=2, Mp=1, Np=2, dV=0.5, dH=0.5,
                          electrical_tilt_deg=102.0)
    return get_ul_preset("uma", bs_antenna=ant, ue_antenna=UEAntenna(M=1, N=1, P=1),
                         carrier=CarrierConfig(mu=1, n_size_grid=n_rb),
                         o2i_model="mixed", o2i_high_loss_ratio=0.2,
                         ue_per_cell=ue_per_cell)


def summary(agg: dict, seconds: float) -> dict:
    keys = [k for k, v in agg.items() if isinstance(v, (int, float, list))]
    out = {k: agg[k] for k in keys}
    out["ue_se_p10"] = float(np.percentile(agg["ue_se"], 10))
    out["ue_se_mean"] = float(np.mean(agg["ue_se"]))
    out["ue_se"] = agg["ue_se"].tolist()
    out["coverage_ue"] = np.concatenate([r.coverage_ue for r in agg["drops"]]).tolist()
    out["seconds"] = seconds
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--drops", type=int, default=4)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--slots", type=int, default=400)
    ap.add_argument("--warmup", type=int, default=60)
    ap.add_argument("--threshold", type=float, default=-3.0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--schemes", default=";".join(SCHEMES), help="names separated by ;")
    ap.add_argument("--out", default="results/long_pusch/system")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cfg = scenario()
    for name in a.schemes.split(";"):
        tag = name.lower().replace(", ", "_").replace(" ", "")
        path = os.path.join(a.out, f"{tag}.json")
        if os.path.exists(path):
            print("skip", path)
            continue
        fb = ULFullBufferConfig(n_slots=a.slots, warmup_slots=a.warmup,
                                channel_update_slots=1, coverage_scheme=name,
                                coverage_sinr_db=a.threshold, max_rank=1)
        t0 = time.time()
        agg = run_ul_full_buffer(cfg, fb, a.drops, seed=a.seed, n_jobs=a.jobs)
        s = summary(agg, time.time() - t0)
        s.update(scheme=name, threshold_db=a.threshold, slots=a.slots, drops=a.drops)
        json.dump(s, open(path, "w"))
        bw = 20e6
        print(f"{name:24s} cell {s['cell_se'] * bw / 1e6:6.2f} Mb/s  UE p5 "
              f"{s['ue_se_p5'] * bw / 1e3:7.1f} kb/s  cov-UE mean "
              f"{s.get('coverage_ue_se_mean', 0) * bw / 1e3:7.1f} kb/s  share "
              f"{100 * s.get('coverage_ue_share', 0):4.1f}%  BLER1 "
              f"{s.get('coverage_bler_first', 0):.3f}  resid "
              f"{s.get('coverage_residual', 0):.4f}  {s['seconds']:.0f} s", flush=True)


if __name__ == "__main__":
    main()

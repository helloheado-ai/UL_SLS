"""Paired comparison of run_ul_sls.py results on the same drops.

    python examples/compare_runs.py results/m6_ol.json results/m7_*.json

The first file is the reference.  Runs of one seed see the same UEs, so the
change of each statistic is bootstrapped over UEs with the same resample
applied to both runs; the bracket is the 90 % interval.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

STATS = {"cell SE": np.mean, "5th pct": lambda x, axis: np.percentile(x, 5, axis=axis),
         "median": np.median}


def compare(ref: np.ndarray, run: np.ndarray, n_boot: int = 1000, seed: int = 0):
    """{statistic: (change, low, high)} in percent."""
    if ref.shape != run.shape:
        raise ValueError("the runs do not have the same UEs")
    idx = np.random.default_rng(seed).integers(0, ref.size, (n_boot, ref.size))
    out = {}
    for name, f in STATS.items():
        b = 100 * (f(run[idx], axis=1) / f(ref[idx], axis=1) - 1)
        out[name] = (100 * (f(run, axis=0) / f(ref, axis=0) - 1), *np.percentile(b, [5, 95]))
    return out


def main(paths):
    runs = [(Path(p).stem, json.loads(Path(p).read_text())) for p in paths]
    ref = np.array(runs[0][1]["ue_se_all"])
    print("| Run | Cell SE | change (%) | 5th pct UE SE | change (%) | Median UE SE | "
          "change (%) | BLER | Tx power p50 (dBm) | At P_CMAX (%) | Median IoT (dB) |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for name, d in runs:
        c = compare(ref, np.array(d["ue_se_all"]))
        t = {k: f"{v[0]:+.1f} [{v[1]:+.1f}, {v[2]:+.1f}]" for k, v in c.items()}
        print(f"| {name} | {d['cell_se']:.2f} | {t['cell SE']} | {d['ue_se_p5']:.3f} | "
              f"{t['5th pct']} | {d['ue_se_p50']:.3f} | {t['median']} | "
              f"{d['bler_first']:.3f} | {d['tx_power_dbm_p50']:.1f} | "
              f"{100 * d['power_limited']:.0f} | {d['iot_db_p50']:.1f} |")


if __name__ == "__main__":
    main(sys.argv[1:])

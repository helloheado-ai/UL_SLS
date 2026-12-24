"""System level: TBoMS, long PUSCH and PUSCH repetition for cell-edge UEs.

    python examples/tboms_system.py --jobs 4            # every scheme, 24 drops
    python examples/tboms_system.py --drops 0-7 --schemes "TBoMS x2, pos1"

The scenario, the settings and the drops are those of
``examples/long_pusch_system.py``: drop d of this script is drop d % 4 of
its seed 1 + d // 4, so drops 0-7 are the eight drops of the earlier study.
Every scheme sees the same drops.  Each finished (scheme, drop) is kept in
``--work``, so an interrupted campaign goes on where it stopped; the merged
result of a scheme goes to ``<out>/<scheme>.json``.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from multiprocessing import get_context

import numpy as np

from long_pusch_system import scenario
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer_drop

SCHEMES = ("Rep x2, pos1", "Rep x2, pos1, bundled", "Rep x2, pos0, bundled",
           "TBoMS x2, pos1", "TBoMS x2, pos0", "TBoMS x2, pos1, bundled",
           "TBoMS x2, pos0, bundled",
           "Long 28, 4 DM-RS", "Long 28, 3 DM-RS", "Long 28, 2 DM-RS", "1 slot, pos1")
SCALARS = ("cell_se", "bler_first", "coverage_tx", "coverage_bler_first", "coverage_residual",
           "coverage_mean_tbs", "coverage_mean_rbs")


def tag(name: str) -> str:
    return name.lower().replace(", ", "_").replace(" ", "")


def run_one(job):
    name, d, slots, warmup, threshold, work = job
    path = os.path.join(work, f"{tag(name)}_{d:03d}.json")
    if os.path.exists(path):
        return name, d, 0.0
    fb = ULFullBufferConfig(n_slots=slots, warmup_slots=warmup, channel_update_slots=1,
                            coverage_scheme=name, coverage_sinr_db=threshold, max_rank=1,
                            cache_rays=True)
    t0 = time.time()
    r = run_ul_full_buffer_drop(scenario(), fb, np.random.default_rng([1 + d // 4, d % 4]))
    out = {k: float(getattr(r, k)) for k in SCALARS}
    out.update(iot_db_p50=float(np.median(r.iot_db)), bandwidth_hz=r.bandwidth_hz,
               ue_kbps=[float(f"{x / 1e3:.5g}") for x in r.ue_throughput_bps],
               coverage_ue=np.flatnonzero(r.coverage_ue).tolist())
    with open(path + ".tmp", "w") as fh:
        json.dump(out, fh)
    os.replace(path + ".tmp", path)
    return name, d, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--drops", default="0-23", help="first-last")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--slots", type=int, default=400)
    ap.add_argument("--warmup", type=int, default=60)
    ap.add_argument("--threshold", type=float, default=-3.0)
    ap.add_argument("--schemes", default=";".join(SCHEMES), help="names separated by ;")
    ap.add_argument("--work", default="/tmp/tboms_system")
    ap.add_argument("--out", default="results/tboms/system")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.drops.split("-"))
    drops, names = range(lo, hi + 1), a.schemes.split(";")
    os.makedirs(a.work, exist_ok=True)
    os.makedirs(a.out, exist_ok=True)
    # drop by drop over the schemes, so a partial campaign is already paired
    jobs = [(n, d, a.slots, a.warmup, a.threshold, a.work) for d in drops for n in names]
    with get_context("spawn").Pool(a.jobs) as pool:
        for i, (n, d, s) in enumerate(pool.imap_unordered(run_one, jobs)):
            print(f"{i + 1}/{len(jobs)} drop {d} {n} {s:.0f} s", flush=True)
    for n in names:
        rows = [json.load(open(os.path.join(a.work, f"{tag(n)}_{d:03d}.json"))) for d in drops]
        with open(os.path.join(a.out, tag(n) + ".json"), "w") as fh:
            json.dump(dict(scheme=n, slots=a.slots, warmup=a.warmup, threshold_db=a.threshold,
                           drops=[dict(drop=d, **r) for d, r in zip(drops, rows)]), fh)


if __name__ == "__main__":
    main()

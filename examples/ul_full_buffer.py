"""M2: full-buffer uplink SU-MIMO, Dense Urban-eMBB A (TR 37.910 benchmark).

    python examples/ul_full_buffer.py --drops 4 --jobs 4 [--slots 200]
        [--precoding codebook|noncodebook|svd] [--ue-ports 4|2]
        [--coherence full|partial|non] [--full-power] [--srs ideal|ls] [--mu]

TR 37.910 Table 5.4.1.2.1-2 (FDD 10 MHz, channel model A / B), SU-MIMO with
a 32-port gNB (8,8,2,1,1;2,8): 4 UE ports 9.88 / 9.23 bit/s/Hz/TRxP average,
0.42 / 0.43 at the 5th percentile; 2 UE ports 7.31 / 7.53 and 0.37 / 0.34.
"""

from __future__ import annotations

import argparse
import json
import time

from nrsls.config.scenario import UEAntenna

from ulsls import PUSCHPowerControl, get_ul_preset
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", default="du-a")
    ap.add_argument("--drops", type=int, default=4)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--slots", type=int, default=200)
    ap.add_argument("--warmup", type=int, default=60)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--precoding", default="codebook")
    ap.add_argument("--coherence", default="full")
    ap.add_argument("--full-power", action="store_true")
    ap.add_argument("--ue-ports", type=int, default=4)
    ap.add_argument("--mcs-table", type=int, default=1)
    ap.add_argument("--p0", type=float, default=-86.0)
    ap.add_argument("--alpha", type=float, default=0.9)
    ap.add_argument("--srs", default="ideal", help="ideal | ls")
    ap.add_argument("--mu", action="store_true", help="UL MU-MIMO")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()

    ue = UEAntenna(M=1, N=2, P=2) if a.ue_ports == 4 else UEAntenna(M=1, N=1, P=2)
    cfg = get_ul_preset(a.preset, ue_antenna=ue,
                        pusch_pc=PUSCHPowerControl(p0_dbm=a.p0, alpha=a.alpha))
    fb = ULFullBufferConfig(n_slots=a.slots, warmup_slots=a.warmup, precoding=a.precoding,
                            coherence=a.coherence, full_power=a.full_power,
                            mcs_table=a.mcs_table, srs_estimation=a.srs, mu_mimo=a.mu)
    t = time.time()
    r = run_ul_full_buffer(cfg, fb, a.drops, seed=a.seed, n_jobs=a.jobs)
    out = {k: v for k, v in r.items() if k not in ("drops", "ue_se")}
    out.update(preset=a.preset, precoding=a.precoding, srs=a.srs, mu=a.mu, coherence=a.coherence,
               full_power=a.full_power, ue_ports=a.ue_ports, p0=a.p0, alpha=a.alpha,
               drops=a.drops, slots=a.slots, n_ue=int(r["ue_se"].size),
               runtime_s=round(time.time() - t))
    print(json.dumps(out, indent=1))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()

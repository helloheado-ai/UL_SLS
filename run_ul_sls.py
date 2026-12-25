"""Command-line driver of the uplink system-level simulator.

Large-scale geometry (M1):

    python run_ul_sls.py geometry --preset du-a --drops 10 --jobs 4

Slot-level simulation (M2-M5), full buffer or FTP model 3:

    python run_ul_sls.py sim --preset du-a --drops 4 --jobs 4 \\
        --precoding codebook --srs ls [--mu] [--traffic ftp3 --rate 4]

Prints a JSON summary (and writes it with --json).  Every option of
ULFullBufferConfig not exposed here can be set with --set key=value
(e.g. --set srs_period_slots=20 --set mu_max_ues=2).
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import time

import numpy as np
from nrsls.config.scenario import UEAntenna
from nrsls.metrics.kpi import percentiles

from ulsls import PUSCHPowerControl, get_ul_preset
from ulsls.engine.geometry import run_ul_large_scale
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer

UE_PORTS = {1: UEAntenna(M=1, N=1, P=1), 2: UEAntenna(M=1, N=1, P=2),
            4: UEAntenna(M=1, N=2, P=2)}


def _parse_set(items, cls):
    names = {f.name: f.type for f in dataclasses.fields(cls)}
    out = {}
    for it in items:
        k, v = it.split("=", 1)
        if k not in names:
            raise SystemExit(f"unknown option {k!r}")
        out[k] = json.loads(v) if v[:1] in "-0123456789[{tfn" else v
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=("geometry", "sim"))
    ap.add_argument("--preset", default="du-a")
    ap.add_argument("--drops", type=int, default=4)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ue-per-cell", type=int, default=None)
    ap.add_argument("--ue-ports", type=int, default=4, choices=(1, 2, 4))
    ap.add_argument("--p-max", type=float, default=23.0, help="P_CMAX [dBm]")
    ap.add_argument("--p0", type=float, default=-86.0)
    ap.add_argument("--alpha", type=float, default=0.9)
    ap.add_argument("--closed-loop", action="store_true",
                    help="closed-loop TPC (TS 38.213 7.1.1 f(i))")
    ap.add_argument("--tpc-target", type=float, default=15.0,
                    help="PUSCH SINR target of the TPC loop [dB]")
    ap.add_argument("--tpc-absolute", action="store_true",
                    help="absolute TPC (tpc-Accumulation disabled)")
    ap.add_argument("--tpc-loop", default="sinr", choices=("sinr", "power"),
                    help="steer the PUSCH SINR to --tpc-target, or the power to "
                         "P0 + alpha PL with the gNB's PL measurement")
    ap.add_argument("--pl-error", type=float, default=0.0, metavar="STD_DB",
                    help="std of the UEs' pathloss estimation error [dB]")
    ap.add_argument("--slots", type=int, default=200)
    ap.add_argument("--warmup", type=int, default=60)
    ap.add_argument("--precoding", default="codebook",
                    choices=("codebook", "noncodebook", "svd"))
    ap.add_argument("--coherence", default="full", choices=("full", "partial", "non"))
    ap.add_argument("--full-power", action="store_true")
    ap.add_argument("--srs", default="ideal", choices=("ideal", "ls", "lmmse"))
    ap.add_argument("--dmrs", default="ideal", choices=("ideal", "lmmse"),
                    help="channel knowledge of the gNB's PUSCH receiver")
    ap.add_argument("--dmrs-cov", default="ideal", choices=("ideal", "sample"),
                    help="interference covariance of the gNB's PUSCH receiver")
    ap.add_argument("--mu", action="store_true")
    ap.add_argument("--mcs-table", type=int, default=1, choices=(1, 2))
    ap.add_argument("--traffic", default="full_buffer", choices=("full_buffer", "ftp3"))
    ap.add_argument("--rate", type=float, default=0.0, help="FTP files/s per UE")
    ap.add_argument("--file-mb", type=float, default=0.5)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)

    base = {"ue_antenna": UE_PORTS[a.ue_ports]}
    if a.ue_per_cell:
        base["ue_per_cell"] = a.ue_per_cell
    cfg = get_ul_preset(a.preset, ue_max_power_dbm=a.p_max,
                        pusch_pc=PUSCHPowerControl(
                            p0_dbm=a.p0, alpha=a.alpha, closed_loop=a.closed_loop,
                            tpc_target_sinr_db=a.tpc_target,
                            tpc_accumulation=not a.tpc_absolute,
                            tpc_loop=a.tpc_loop, pl_error_std_db=a.pl_error), **base)
    t = time.time()
    out = {"preset": a.preset, "drops": a.drops, "seed": a.seed, "p0": a.p0,
           "alpha": a.alpha, "p_max": a.p_max, "ue_ports": a.ue_ports,
           "closed_loop": a.closed_loop, "pl_error_std_db": a.pl_error}
    if a.closed_loop:
        out.update(tpc_loop=a.tpc_loop, tpc_accumulation=not a.tpc_absolute)
        if a.tpc_loop == "sinr":
            out.update(tpc_target_db=a.tpc_target)
    if a.mode == "geometry":
        s = run_ul_large_scale(cfg, a.drops, seed=a.seed, n_jobs=a.jobs)
        out.update(n_ue=int(s.geometry_db.size),
                   coupling_loss_db=percentiles(s.coupling_loss_db),
                   ul_geometry_db=percentiles(s.geometry_db),
                   dl_geometry_db=percentiles(s.dl_geometry_db),
                   tx_power_dbm=percentiles(s.tx_power_dbm),
                   power_limited=float(s.power_limited.mean()),
                   iot_db=percentiles(s.iot_db))
    else:
        fb = ULFullBufferConfig(
            n_slots=a.slots, warmup_slots=a.warmup, precoding=a.precoding,
            coherence=a.coherence, full_power=a.full_power, srs_estimation=a.srs,
            dmrs_estimation=a.dmrs, dmrs_covariance=a.dmrs_cov,
            mu_mimo=a.mu, mcs_table=a.mcs_table, traffic=a.traffic,
            ftp_rate_per_ue=a.rate, ftp_file_bytes=a.file_mb * 1e6,
            **_parse_set(a.set, ULFullBufferConfig))
        r = run_ul_full_buffer(cfg, fb, a.drops, seed=a.seed, n_jobs=a.jobs)
        out.update({k: v for k, v in r.items() if k not in ("drops", "ue_se", "file_upt_bps")})
        out["ue_se_all"] = r["ue_se"].tolist()
        out.update(precoding=a.precoding, coherence=a.coherence, full_power=a.full_power,
                   srs=a.srs, dmrs=a.dmrs, dmrs_cov=a.dmrs_cov, mu=a.mu, traffic=a.traffic, rate=a.rate,
                   n_ue=int(r["ue_se"].size), slots=a.slots)
    out["runtime_s"] = round(time.time() - t)
    print(json.dumps(out, indent=1))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()

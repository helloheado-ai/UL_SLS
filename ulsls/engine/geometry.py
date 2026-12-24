"""Uplink large-scale geometry under full load (milestone M1).

Every cell's band is shared equally (FDMA) by the UEs it serves: a UE of a
cell with K served UEs gets M_RB = floor(N_RB / K) resource blocks, and
transmits on them with the open-loop PUSCH power of TS 38.213 clause 7.1.1.
All cells are fully loaded, so on any RB of cell c a UE u of another cell
interferes with probability w_u = M_RB,u / N_RB (its share of its own
cell's band, RB positions being independent between cells).  The mean
interference per RB at the receiver of cell c is then

    I_c = sum_{c' != c} sum_{u in c'} w_u PSD_u CG[c, u]

with PSD_u = P_u / M_RB,u the UE's power per RB and CG the (reciprocal)
coupling gain.  The uplink geometry of UE u, served by s(u), is the
wideband SINR per RB

    G_u = PSD_u CG[s(u), u] / (I_s(u) + N_RB)

and the interference over thermal of cell c is IoT_c = (I_c + N_RB) / N_RB.
No fast fading and no receiver combining gain: like the DL geometry this is
a port-0, large-scale quantity.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np
from nrsls.engine.simulator import parallel_map
from nrsls.link.link_budget import db2lin, lin2db

from ..config.ul_scenario import ULScenarioConfig
from ..power.pusch_pc import power_headroom_db, pusch_power_dbm
from .drop import ULDrop, generate_ul_drop


@dataclass
class ULGeometry:
    """Uplink large-scale results of one drop."""

    m_rb: np.ndarray               # (U,) RBs per UE
    pathloss_db: np.ndarray        # (U,) PL used by power control
    tx_power_dbm: np.ndarray       # (U,) PUSCH power
    psd_dbm: np.ndarray            # (U,) power per RB
    power_limited: np.ndarray      # (U,) P_PUSCH clipped at P_CMAX
    headroom_db: np.ndarray        # (U,) type-1 power headroom
    rx_psd_dbm: np.ndarray         # (U,) received signal per RB at s(u)
    interference_dbm: np.ndarray   # (C,) mean interference per RB
    iot_db: np.ndarray             # (C,) interference over thermal
    geometry_db: np.ndarray        # (U,) uplink SINR per RB


def pc_pathloss_db(drop: ULDrop) -> np.ndarray:
    """PL each UE uses for power control: ``pusch_pc.pathloss_reference``
    plus the UE's estimation error (``pusch_pc.pl_error_std_db``)."""
    if drop.cfg.pusch_pc.pathloss_reference == "coupling":
        pl = drop.coupling_loss_db
    else:
        dl = drop.dl
        pl = dl.per_ut(dl.pathloss_db + dl.shadow_fading_db + dl.penetration_db)
    return pl if drop.pl_error_db is None else pl + drop.pl_error_db


def equal_share_rbs(drop: ULDrop) -> np.ndarray:
    """RBs per UE: each cell's band split evenly over its served UEs."""
    n_served = np.bincount(drop.serving_cell, minlength=drop.n_cells)
    return np.maximum(drop.cfg.n_rb // n_served[drop.serving_cell], 1)


def ul_geometry(drop: ULDrop, m_rb=None) -> ULGeometry:
    cfg = drop.cfg
    pc = cfg.pusch_pc
    # closed-loop TPC acts in the slot loop; the large-scale geometry is
    # its starting point, f = 0
    n_rb = cfg.n_rb
    mu = cfg.base.carrier.mu
    m_rb = equal_share_rbs(drop) if m_rb is None else np.broadcast_to(
        np.asarray(m_rb, int), (drop.n_ue,))
    pl = pc_pathloss_db(drop)
    p_tx = pusch_power_dbm(pc, cfg.ue_max_power_dbm, m_rb, mu, pl)
    hr = power_headroom_db(pc, cfg.ue_max_power_dbm, m_rb, mu, pl)
    psd = p_tx - 10.0 * np.log10(m_rb)

    serving = drop.serving_cell
    u = np.arange(drop.n_ue)
    rx = psd[None, :] + drop.coupling_gain_db              # (C, U) per RB
    w = m_rb / n_rb                                        # activity per RB
    contrib = db2lin(rx) * w[None, :]
    contrib[serving, u] = 0.0                              # own-cell UEs
    i_lin = contrib.sum(axis=1)                            # (C,)
    n_lin = db2lin(drop.noise_dbm_per_rb)
    s_lin = db2lin(rx[serving, u])
    return ULGeometry(
        m_rb=np.asarray(m_rb), pathloss_db=pl, tx_power_dbm=p_tx, psd_dbm=psd,
        power_limited=hr < 0, headroom_db=hr, rx_psd_dbm=rx[serving, u],
        interference_dbm=lin2db(i_lin), iot_db=lin2db((i_lin + n_lin) / n_lin),
        geometry_db=lin2db(s_lin / (i_lin[serving] + n_lin)))


# ----------------------------------------------------------------------------
# multi-drop driver
# ----------------------------------------------------------------------------

@dataclass
class ULLargeScaleStats:
    """Per-UE (and per-cell) uplink large-scale results over drops."""

    coupling_loss_db: np.ndarray
    dl_geometry_db: np.ndarray
    geometry_db: np.ndarray
    tx_power_dbm: np.ndarray
    psd_dbm: np.ndarray
    power_limited: np.ndarray
    m_rb: np.ndarray
    iot_db: np.ndarray            # per cell
    drop: np.ndarray

    @classmethod
    def concat(cls, parts):
        return cls(**{f.name: np.concatenate([getattr(p, f.name) for p in parts])
                      for f in fields(cls)})


def ul_drop_stats(cfg: ULScenarioConfig, seed: int, index: int) -> ULLargeScaleStats:
    """Drop ``index`` of seed ``seed``: the same stream as nrsls's drops."""
    d = generate_ul_drop(cfg, np.random.default_rng([seed, index]))
    g = ul_geometry(d)
    return ULLargeScaleStats(
        coupling_loss_db=d.coupling_loss_db, dl_geometry_db=d.dl.geometry_db,
        geometry_db=g.geometry_db, tx_power_dbm=g.tx_power_dbm,
        psd_dbm=g.psd_dbm, power_limited=g.power_limited, m_rb=g.m_rb,
        iot_db=g.iot_db, drop=np.full(d.n_ue, index))


def _worker(args):
    return ul_drop_stats(*args)


def run_ul_large_scale(cfg: ULScenarioConfig, n_drops: int, seed: int = 1,
                       n_jobs: int = 1) -> ULLargeScaleStats:
    jobs = [(cfg, seed, i) for i in range(n_drops)]
    return ULLargeScaleStats.concat(parallel_map(_worker, jobs, n_jobs))

"""Full-buffer uplink SU-MIMO system simulation of one drop (milestone M2).

Per drop:
  * the shared large-scale drop with its clusters (``nrsls``), seen from the
    uplink (``engine/drop.py``): DL-RSRP association, reciprocal channels;
  * explicit MIMO links per UE: its serving cell plus the ``k_interferers``
    strongest other cells (the same link set as the downlink simulator);
    every other cell receives the UE as white interference at its coupling
    gain;
  * the uplink channel H_UL[f] = H_DL[f]^T (gNB ports x UE ports) of every
    explicit link, per group of ``rb_step`` RBs, refreshed every
    ``channel_update_slots`` slots, in units of the gNB noise per RE.

Per slot:
  1. SRS: every ``srs_period_slots`` the gNB measures each UE's channel
     (ideal estimate here), whitens it with the cell's time-averaged
     interference covariance (what the gNB measures on its received
     signal), and picks the rank and wideband TPMI (``phy/precoding.py``)
     at the UE's reference PSD; the result, with the per-RBG SINR
     estimate, is usable ``srs_delay_slots`` later;
  2. each cell schedules its RBGs: due HARQ retransmissions first (same
     RBGs, precoder, MCS and power), then a power-aware proportional fair
     allocation: RBG by RBG, the UE with the largest marginal rate gain over
     its average throughput, where giving a UE more RBGs lowers its power
     per RB once P_CMAX caps it (TS 38.213 7.1.1);
  3. every scheduled UE transmits at its PUSCH power on its RBGs; each gNB
     whitens with the covariance of the co-channel UEs actually scheduled in
     other cells (MMSE-IRC) and gets each layer's SINR;
  4. MIESM -> BLER (``nrdlsim``) decides each TB; chase combining across
     retransmissions; OLLA on first-transmission ACK/NACKs; each cell
     tracks its interference covariance (EWMA), which the next SRS-based
     decisions use.

KPIs after ``warmup_slots``: UE throughput and spectral efficiency, cell
spectral efficiency, BLER, rank, MCS, UE transmit power, IoT.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Optional

import numpy as np
from nrdlsim import mcs_tables, tbs as tbs_mod
from nrsls.engine.link import decode_tb, make_tb
from nrsls.engine.simulator import parallel_map
from nrsls.mac.link_adaptation import LinkAdaptation
from nrsls.phy.sinr import mmse_sinr, whitening
from nrsls.propagation.fast_fading import channel_batch, concat_clusters, subset_clusters

from ..config.ul_scenario import ULScenarioConfig
from ..power.pusch_pc import pusch_power_dbm, tpc_command, tpc_update
from ..phy.dmrs import estimated_sinr, lmmse_estimate, sample_covariance
from ..phy.precoding import (gram, select_noncodebook, select_precoder, sinr_from_gram,
                              ue_precoders)
from .coverage import MCS_TABLE as cov_mcs_table, CoverageLink
from .drop import DMRS_KEY, generate_ul_drop, side_rng
from .geometry import equal_share_rbs, pc_pathloss_db, ul_geometry
from .ray_cache import RayCache
from .srs import SRSTracker


def default_rbg_size(n_rb: int) -> int:
    """TS 38.214 Table 6.1.2.2.1-1, configuration 1."""
    for limit, p in ((36, 2), (72, 4), (144, 8)):
        if n_rb <= limit:
            return p
    return 16


@dataclass
class ULFullBufferConfig:
    n_slots: int = 200
    warmup_slots: int = 60
    k_interferers: int = 8
    rb_step: int = 2                 # RBs per channel frequency point
    channel_update_slots: int = 10
    srs_period_slots: int = 10
    srs_delay_slots: int = 2         # SRS -> TPMI/MCS usable in a grant
    rbg_size: Optional[int] = None   # None: TS 38.214 Table 6.1.2.2.1-1 config 1
    # 'codebook' (TPMI), 'noncodebook' (UE precoders + SRI) or 'svd' (ideal)
    precoding: str = "codebook"
    coherence: str = "full"          # UE coherence: 'full', 'partial', 'non'
    full_power: bool = False         # Rel-16 full power: every TPMI at ||W|| = 1
    max_rank: int = 4
    # SRS channel estimation (M3): 'ideal', or 'ls': least squares on the
    # SRS comb, noise plus interference at the cell's measured level.  The
    # SRS power follows TS 38.213 7.3.1 with P0 / alpha of the PUSCH unless
    # given, over the full band (srs_bw_rb, None: the carrier), split over the
    # UE's ports; each channel point averages (12 / comb) x rb_step x symbols REs
    srs_estimation: str = "ideal"
    srs_p0_dbm: Optional[float] = None
    srs_alpha: Optional[float] = None
    srs_bw_rb: Optional[int] = None
    srs_comb: int = 4
    srs_symbols: int = 1             # SRS symbols per occasion (N_symb, TS 38.211 6.4.1.4)
    # 'lmmse': the same LS estimate, then weighted against the noise with the
    # UE's mean received power, which the gNB averages over the band and over
    # occasions (weight srs_level_forget of a new one).  The predicted SINR is
    # the mean over what the noise leaves open, instead of the raw estimate
    srs_level_forget: float = 0.1
    # frequency hopping (TS 38.211 6.4.1.4.3): the UE sounds srs_hop_rb RBs at a
    # time (None: the whole SRS band), with its full power on them, and moves on
    # every srs_repetition symbols (R; None: all symbols of the occasion).  The
    # other RBs keep their last estimate
    srs_hop_rb: Optional[int] = None
    srs_repetition: Optional[int] = None
    # what the SRS costs the PUSCH.  None: nothing.  'same': the last srs_symbols
    # symbols of an SRS slot carry no PUSCH in any cell (the SRS of the UEs of a
    # cell fill the band), and a repetition or TBoMS that touches an SRS slot uses
    # the shorter allocation in both its slots, as NR has one symbol allocation for
    # all slots.  'per_slot': every slot loses only its own SRS symbols
    # (lls/long_pusch.py, shorten_for_srs)
    srs_cost: Optional[str] = None
    mcs_table: int = 1               # 1: 64QAM, 2: 256QAM (TS 38.214 5.1.3.1)
    target_bler: float = 0.1
    olla_step_db: float = 0.5
    # OLLA fast start (nrsls LinkAdaptation): the first olla_fast_samples
    # ACK/NACKs of each UE move it olla_fast_gain times the normal steps.  The
    # SRS-based estimate whitens with the time-averaged covariance, which is
    # whiter than the interferers of one slot, so it is pessimistic by a few
    # dB and OLLA must climb at first
    olla_fast_gain: float = 4.0
    olla_fast_samples: int = 30
    harq_max_tx: int = 4
    harq_rtt_slots: int = 8
    pf_window_slots: float = 100.0
    max_ues_per_slot: int = 0        # per cell (PDCCH limit); 0: no limit
    # UL MU-MIMO (M4): each SU allocation of the PF scheduler can take
    # co-scheduled partners on the same RBGs, greedily, while the estimated
    # sum of PF metrics grows; partners use a precoder of at most
    # mu_max_rank layers, chosen at the SRS occasion like the SU one
    mu_mimo: bool = False
    mu_max_ues: int = 4              # UEs per co-scheduled group
    mu_max_layers: int = 8           # layers per group (DM-RS ports)
    mu_max_rank: int = 2
    # traffic (M5): 'full_buffer', or 'ftp3', FTP model 3 (TR 36.814
    # A.2.1.3.2, TR 38.802): files of ftp_file_bytes arrive at every UE as a
    # Poisson process of ftp_rate_per_ue files/s, and the UE sends them
    # first in first out; files arriving after warm-up are counted for UPT
    traffic: str = "full_buffer"
    ftp_file_bytes: float = 0.5e6
    ftp_rate_per_ue: float = 0.0
    dmrs_re_per_rb: int = 24         # 1 + 1 additional DM-RS symbol, type 1
    # receiver knowledge (phy/dmrs.py): 'ideal', or 'lmmse': the gNB combines on
    # a DM-RS estimate whose noise averages over dmrs_avg_rb RBs (a frequency
    # LMMSE filter reaches 1.5-3 RBs with the delay spreads of Dense Urban)
    dmrs_estimation: str = "ideal"
    dmrs_avg_rb: float = 2.0
    # interference covariance of the combiner: 'ideal', or 'sample': from the
    # DM-RS residuals of each RBG, with diagonal loading dmrs_cov_loading
    # (share of the mean diagonal); needs dmrs_estimation = 'lmmse'.  Coverage-
    # mode TBs take the covariance estimate only: their link abstraction already
    # has the channel error of their own DM-RS pattern
    dmrs_covariance: str = "ideal"
    dmrs_cov_loading: float = 0.01
    iot_forget: float = 0.1          # EWMA weight of the cell's interference covariance
    link_batch: int = 128
    # keep every ray's static terms in memory and only advance the Doppler
    # phases (engine/ray_cache.py): the same channel, several times faster when
    # channel_update_slots is small, at ~70 MB per drop for 1 x 4 ports
    cache_rays: bool = False
    # coverage mode (ulsls.engine.coverage): a UE whose predicted SINR on
    # its grant is below coverage_sinr_db sends with this link-level scheme
    # (e.g. 'Rep x2, pos1', 'Long 28, 2 DM-RS', '1 slot, pos1'); None: off.
    # Needs 1-port UEs and SU-MIMO.
    coverage_scheme: Optional[str] = None
    coverage_sinr_db: float = -3.0


@dataclass
class ULFullBufferResult:
    ue_throughput_bps: np.ndarray
    ue_se: np.ndarray
    cell_se: float
    bler_first: float
    mean_rank: float
    rank_hist: tuple
    mean_mcs: float
    mean_rbs: float                  # RBs per new transmission
    tx_power_dbm: np.ndarray         # per UE, mean P_PUSCH over its transmissions
    power_limited: float             # share of new transmissions at P_CMAX
    iot_db: np.ndarray               # per cell, mean after warm-up
    serving_cell: np.ndarray
    coupling_loss_db: np.ndarray
    bandwidth_hz: float
    n_cells: int
    tpmi_coherence: tuple = ()       # share of new tx with non / partial / full TPMIs
    mean_group_size: float = 1.0     # UEs per new allocation (MU-MIMO)
    mu_fraction: float = 0.0         # new transmissions that are co-scheduled
    # FTP: used RBG-slots / all RBG-slots after warm-up (1 with full buffer),
    # user-perceived throughput (size / (completion - arrival)) of every
    # counted file that completed, the counted files and the ones still open
    resource_utilization: float = 1.0
    file_upt_bps: np.ndarray = field(default_factory=lambda: np.zeros(0))
    files_counted: int = 0
    files_open: int = 0
    # closed-loop TPC: f per UE at the end, share of commands -4, -1, 0, 1, 3, 4 dB
    tpc_f_db: np.ndarray = field(default_factory=lambda: np.zeros(0))
    tpc_cmd_hist: tuple = ()
    pusch_sinr_db: np.ndarray = field(default_factory=lambda: np.zeros(0))  # per UE, mean measured
    # coverage mode
    coverage_ue: np.ndarray = field(default_factory=lambda: np.zeros(0, bool))
    coverage_tx: int = 0             # first transmissions in coverage mode
    coverage_bler_first: float = 0.0
    coverage_residual: float = 0.0   # TBs lost after harq_max_tx transmissions
    coverage_mean_tbs: float = 0.0
    coverage_mean_rbs: float = 0.0


def _links(cg: np.ndarray, serving: np.ndarray, k: int) -> np.ndarray:
    """(U, 1+K): serving cell, then the K strongest other cells."""
    order = np.argsort(-cg, axis=0)
    return np.array([[serving[u]] + [c for c in order[:, u] if c != serving[u]][:k]
                     for u in range(cg.shape[1])])


def run_ul_full_buffer_drop(cfg: ULScenarioConfig, fb: ULFullBufferConfig,
                            rng) -> ULFullBufferResult:
    if fb.precoding not in ("codebook", "noncodebook", "svd"):
        raise ValueError("precoding must be 'codebook', 'noncodebook' or 'svd'")
    if fb.traffic not in ("full_buffer", "ftp3"):
        raise ValueError("traffic must be 'full_buffer' or 'ftp3'")
    if fb.srs_estimation not in ("ideal", "ls", "lmmse"):
        raise ValueError("srs_estimation must be 'ideal', 'ls' or 'lmmse'")
    srs_rep = fb.srs_repetition or fb.srs_symbols
    if fb.srs_symbols % srs_rep:
        raise ValueError("srs_symbols must be a multiple of srs_repetition")
    if fb.srs_hop_rb and (fb.srs_bw_rb or fb.srs_hop_rb % fb.rb_step):
        raise ValueError("srs_hop_rb needs srs_bw_rb None and a multiple of rb_step")
    if not fb.srs_hop_rb and srs_rep != fb.srs_symbols:
        raise ValueError("srs_repetition below srs_symbols needs srs_hop_rb")
    if fb.srs_cost not in (None, "same", "per_slot"):
        raise ValueError("srs_cost must be None, 'same' or 'per_slot'")
    if fb.srs_cost and fb.srs_symbols > 4:
        raise ValueError("srs_cost supports up to 4 SRS symbols")
    if fb.dmrs_estimation not in ("ideal", "lmmse"):
        raise ValueError("dmrs_estimation must be 'ideal' or 'lmmse'")
    if fb.dmrs_covariance not in ("ideal", "sample"):
        raise ValueError("dmrs_covariance must be 'ideal' or 'sample'")
    if fb.dmrs_covariance == "sample" and fb.dmrs_estimation == "ideal":
        raise ValueError("dmrs_covariance 'sample' needs dmrs_estimation 'lmmse'")
    base = cfg.base
    d = generate_ul_drop(cfg, rng, keep_clusters=True)
    dl, lay = d.dl, d.dl.layout
    n_ue, n_cells = d.n_ue, d.n_cells
    car = base.carrier
    n_rb, scs, t_slot, mu = car.n_size_grid, car.subcarrier_spacing_hz, car.slot_duration_s, car.mu
    lam = 3e8 / base.carrier_freq_hz
    k = min(fb.k_interferers, n_cells - 1)
    serving = d.serving_cell

    # --- units: the gNB noise per RE ---
    n0_mw = 10 ** ((-174 + 10 * np.log10(scs) + cfg.gnb_noise_figure_db) / 10)
    cells = _links(d.coupling_gain_db, serving, k)                 # (U, 1+K)
    sites = lay.cell_site[cells]
    uu = np.repeat(np.arange(n_ue)[:, None], k + 1, axis=1)
    loss_db = (dl.pathloss_db + dl.shadow_fading_db + dl.penetration_db)[sites, uu]
    amp = np.sqrt(10 ** (-loss_db / 10) / n0_mw)                   # per sqrt(mW/RE)
    explicit = np.zeros((n_cells, n_ue), bool)
    explicit[cells, uu] = True
    # white interference gain (per mW/RE of the UE) at every non-explicit cell
    white_gain = np.where(explicit, 0.0, 10 ** (d.coupling_gain_db / 10) / n0_mw)

    # --- clusters of every explicit link, flat order l = u (1+K) + j ---
    flat_sites, flat_ues = sites.reshape(-1), uu.reshape(-1)
    parts, pos, start = [], np.empty(flat_sites.size, int), 0
    for s in range(lay.n_sites):
        m = np.nonzero(flat_sites == s)[0]
        if m.size:
            parts.append(subset_clusters(dl.clusters[s], flat_ues[m]))
            pos[m] = start + np.arange(m.size)
            start += m.size
    cl_all = concat_clusters(parts)
    dl.clusters = None
    bearing = lay.cell_bearing_deg[cells].reshape(-1)
    d3d = dl.d3d_m[flat_sites, flat_ues]
    phi = rng.uniform(0, 2 * np.pi, n_ue)
    speed = np.full(n_ue, base.ue_speed_kmh / 3.6)
    if base.in_car_speed_kmh is not None:
        speed[dl.ues.in_car] = base.in_car_speed_kmh / 3.6
    vel = (speed[:, None] * np.stack([np.cos(phi), np.sin(phi), np.zeros(n_ue)], -1))[flat_ues]

    # --- frequency grid and RBGs ---
    rbg_size = fb.rbg_size or default_rbg_size(n_rb)
    first_rb = np.arange(0, n_rb, fb.rb_step)
    nrb_f = np.minimum(fb.rb_step, n_rb - first_rb)
    f_hz = (first_rb + (nrb_f - 1) / 2 - (n_rb - 1) / 2) * 12 * scs
    rbg_f = first_rb // rbg_size
    n_rbg = int(np.ceil(n_rb / rbg_size))
    rb_per_rbg = np.bincount(np.arange(n_rb) // rbg_size, minlength=n_rbg)
    n_f = len(f_hz)
    rbg_mask = rbg_f[None, :] == np.arange(n_rbg)[:, None]          # (n_rbg, F)
    bs, ue_ant = base.bs_antenna, base.ue_antenna
    n_s, n_u = bs.n_ports, ue_ant.n_ports
    max_rank = min(fb.max_rank, n_u, n_s)

    link_sets = [np.arange(a, min(a + fb.link_batch, len(pos)))
                 for a in range(0, len(pos), fb.link_batch)]
    ray_caches = ([RayCache(subset_clusters(cl_all, pos[fl]), bearing[fl], bs, ue_ant,
                            f_hz, vel[fl], lam, d3d[fl]) for fl in link_sets]
                  if fb.cache_rays else None)

    def channels(t):
        """UL channels (U, 1+K, F, n_s, n_u) at time t."""
        h = np.empty((len(pos), n_f, n_u, n_s), np.complex64)
        for i, fl in enumerate(link_sets):
            h[fl] = (ray_caches[i].at(t) if ray_caches else
                     channel_batch(subset_clusters(cl_all, pos[fl]), bearing[fl], bs,
                                   ue_ant, f_hz, t, vel[fl], lam, d3d[fl]))
        h *= amp.reshape(-1)[:, None, None, None]
        return np.swapaxes(h, -1, -2).reshape(n_ue, k + 1, n_f, n_s, n_u)

    # --- power control ---
    pc, p_cmax = cfg.pusch_pc, cfg.ue_max_power_dbm
    pl = pc_pathloss_db(d)

    # closed loop: f per UE, the gNB's filtered PUSCH SINR per UE normalised
    # to 1 mW/RE (dB), and whether the UE's last PUSCH hit P_CMAX / P_min
    f_cl = np.zeros(n_ue)
    pl_gnb = np.full(n_ue, np.nan)                 # the gNB's own PL measurement
    sinr_norm = np.full(n_ue, np.nan)
    at_max = np.zeros(n_ue, bool)
    at_min = np.zeros(n_ue, bool)
    tpc_log = []

    psd_memo = {}

    def psd_mw(u, m_rb):
        """(P_PUSCH [dBm], power per RE [mW]) of UE u on m_rb RBs."""
        key = (u, m_rb, f_cl[u])
        if key not in psd_memo:
            p = float(pusch_power_dbm(pc, p_cmax, m_rb, mu, pl[u], f_cl[u]))
            psd_memo[key] = p, 10 ** (p / 10) / (12 * m_rb)
        return psd_memo[key]

    def tpc(u, m_rb):
        """The TPC command of a new grant of m_rb RBs: steer the predicted
        PUSCH SINR to the target, then update f."""
        if not pc.closed_loop:
            return
        if pc.tpc_loop == "power":
            if np.isnan(pl_gnb[u]):
                return
            err = pc.alpha * pl_gnb[u] - (pc.alpha * pl[u] + f_cl[u])
        else:
            if np.isnan(sinr_norm[u]):
                return
            _, psd = psd_mw(u, m_rb)
            err = pc.tpc_target_sinr_db - (sinr_norm[u] + 10 * np.log10(psd))
        acc = pc.tpc_accumulation
        delta = tpc_command(err if acc else f_cl[u] + err, acc)
        f_cl[u] = tpc_update(f_cl[u], delta, acc, at_max[u], at_min[u])
        tpc_log.append(delta)

    m_ref = equal_share_rbs(d)                                     # reference allocation
    # SRS: power per port and RE, REs averaged per channel point
    srs_bw = fb.srs_hop_rb or fb.srs_bw_rb or n_rb                 # per symbol
    srs_pc = replace(pc, p0_dbm=pc.p0_dbm if fb.srs_p0_dbm is None else fb.srs_p0_dbm,
                     alpha=pc.alpha if fb.srs_alpha is None else fb.srs_alpha)

    def srs_port_re():
        """SRS power per port and RE [mW]; TS 38.213 7.3.1 with the PUSCH
        closed-loop state (srs-PowerControlAdjustmentStates sameAsFci2)."""
        p_srs = pusch_power_dbm(srs_pc, p_cmax, srs_bw, mu, pl, f_cl)
        return 10 ** (p_srs / 10) / n_u / (srs_bw * 12 / fb.srs_comb)
    srs_avg = 12 / fb.srs_comb * fb.rb_step * srs_rep
    srs = SRSTracker(n_ue, first_rb, n_rb, fb, srs_rep, serving) if (
        fb.srs_hop_rb or fb.srs_estimation == "lmmse") else None
    srng = rng.spawn(1)[0]                                         # SRS noise stream
    drng = side_rng(rng, DMRS_KEY)                                 # DM-RS noise stream
    ftp = fb.traffic == "ftp3"
    has_data = np.ones(n_ue, bool)
    if ftp:
        # files from their own child stream: the same arrivals for every scheme
        trng = rng.spawn(1)[0]
        t_end = fb.n_slots * t_slot
        n_arr = trng.poisson(fb.ftp_rate_per_ue * t_end, n_ue)
        arr_t = trng.uniform(0, t_end, int(n_arr.sum()))
        arr_u = np.repeat(np.arange(n_ue), n_arr)
        order = np.argsort(arr_t, kind="stable")
        arr_t, arr_u = arr_t[order], arr_u[order]
        size_bits = int(round(fb.ftp_file_bytes * 8))
        files = [[] for _ in range(n_ue)]          # [arrival, bits left, counted, size]
        unsched = np.zeros(n_ue, np.int64)         # bits not yet in a TB
        n_arrived, upt, n_counted = 0, [], 0
        se_cap = 5.55 if fb.mcs_table == 1 else 7.4
        has_data[:] = False
    ru_used = ru_all = 0
    iot0 = 10 ** (ul_geometry(d).iot_db / 10)                      # initial estimate
    r_avg = iot0[:, None, None, None] * np.eye(bs.n_ports) * np.ones((1, len(f_hz), 1, 1))

    # --- link adaptation ---
    n_re = tbs_mod.re_per_rb(14, fb.dmrs_re_per_rb, 0)
    n_lost = fb.srs_symbols if fb.srs_cost else 0                  # in an SRS slot
    la = LinkAdaptation(n_ue, fb.mcs_table, fb.target_bler, n_re, fb.olla_step_db,
                        fast_gain=fb.olla_fast_gain, fast_samples=fb.olla_fast_samples)
    la_mu = LinkAdaptation(n_ue, fb.mcs_table, fb.target_bler, n_re, fb.olla_step_db,
                           fast_gain=fb.olla_fast_gain, fast_samples=fb.olla_fast_samples)
    served = [np.nonzero(serving == c)[0] for c in range(n_cells)]

    cov = None
    if fb.coverage_scheme:
        if n_u != 1 or fb.mu_mimo:
            raise ValueError("coverage mode needs 1-port UEs and SU-MIMO")
        cov = CoverageLink(fb.coverage_scheme, n_s, scs, base.carrier_freq_hz,
                           fb.target_bler, srs_per_slot=fb.srs_cost == "per_slot")
        la_cov = LinkAdaptation(n_ue, fb.mcs_table, fb.target_bler, n_re,
                                fb.olla_step_db, fast_gain=fb.olla_fast_gain,
                                fast_samples=fb.olla_fast_samples)
    speed_kmh = speed * 3.6
    cont = []                                                      # 2nd slot due
    cov_ue = np.zeros(n_ue, bool)
    cov_first = cov_nack = cov_lost = 0
    cov_tbs, cov_rbs = [], []

    pending = []                                                   # (avail, u, report)
    report = [None] * n_ue                                         # dict per UE
    harq = []                                                      # pending retx
    pf_avg = np.ones(n_ue)
    bits = np.zeros(n_ue)
    p_sum, p_cnt = np.zeros(n_ue), np.zeros(n_ue)
    s_sum, s_cnt = np.zeros(n_ue), np.zeros(n_ue)
    n_first = n_nack = n_limited = 0
    rank_log, mcs_log, rb_log, coh_log, grp_log = [], [], [], [], []
    iot_log = []
    h = None

    for slot in range(fb.n_slots):
        if slot % fb.channel_update_slots == 0:
            h = channels(slot * t_slot)
        meas = slot >= fb.warmup_slots
        # data REs per RB of this slot, and the SRS symbols in each slot of a
        # coverage-mode transmission that starts here
        n_re_slot = n_re - (12 * n_lost if slot % fb.srs_period_slots == 0 else 0)
        lost = tuple(n_lost if (slot + j) % fb.srs_period_slots == 0 else 0
                     for j in range(cov.n_slots)) if cov else ()
        if ftp:
            while n_arrived < arr_t.size and arr_t[n_arrived] < slot * t_slot:
                u = arr_u[n_arrived]
                files[u].append([arr_t[n_arrived], size_bits,
                                 arr_t[n_arrived] >= fb.warmup_slots * t_slot, size_bits])
                n_counted += files[u][-1][2]
                unsched[u] += size_bits
                n_arrived += 1
            has_data = unsched > 0

        # 1. SRS-based precoder / rank selection, whitened with the cell's
        #    time-averaged interference covariance (IRC-aware estimate)
        if slot % fb.srs_period_slots == 0:
            linv_avg = whitening(r_avg)                            # (C, F, S, S)
            in_lvl = np.real(np.trace(r_avg, axis1=-2, axis2=-1)) / n_s   # (C, F)
            srs_re = srs_port_re()
            for u in range(n_ue):
                c = serving[u]
                _, psd_ref = psd_mw(u, m_ref[u])
                h_true = h[u, 0]                                   # (F, n_s, n_u)
                h_est = h_true
                if fb.srs_estimation != "ideal":
                    var = in_lvl[c] / (srs_re[u] * srs_avg)    # (F,)
                    e = (srng.standard_normal(h_true.shape)
                         + 1j * srng.standard_normal(h_true.shape)) / np.sqrt(2)
                    h_est = h_true + np.sqrt(var)[:, None, None] * e
                    if srs is not None:
                        h_est, var = srs.update(u, slot // fb.srs_period_slots, h_est, var)
                if pc.closed_loop and pc.tpc_loop == "power":
                    # SRS received power per port, noise removed -> PL
                    on = slice(None) if srs is None else np.isfinite(var)
                    p_h = np.mean(np.abs(h_est[on]) ** 2)
                    if fb.srs_estimation != "ideal":
                        p_h = p_h - np.mean(var[on])
                    if p_h > 0:
                        pl_u = -10 * np.log10(p_h * n0_mw)
                        pl_gnb[u] = (pl_u if np.isnan(pl_gnb[u]) else
                                     (1 - pc.tpc_filter) * pl_gnb[u] + pc.tpc_filter * pl_u)
                if fb.srs_estimation == "lmmse":
                    h_est, var = srs.shrink(u, h_est, var)     # var: what stays open
                hs = linv_avg[c] @ h_est                           # whitened estimate
                g_hs = gram(hs)
                if fb.srs_estimation == "lmmse":
                    g_hs = g_hs + (var * np.real(np.einsum(
                        "fij,fij->f", np.conj(linv_avg[c]), linv_avg[c])))[:, None, None] \
                        * np.eye(n_u)
                elif fb.srs_estimation == "ls":
                    # remove the estimation-noise bias E[E^H L^-H L^-1 E] =
                    # var tr(L^-H L^-1) I, which otherwise inflates every
                    # eigenvalue and pushes the rank up
                    seen = np.isfinite(var)                    # sounded at least once
                    bias = np.where(seen, var, 0.0) * np.real(np.einsum("fij,fij->f", np.conj(linv_avg[c]),
                                                   linv_avg[c]))
                    g_hs = g_hs - bias[:, None, None] * np.eye(n_u)
                    # back to positive semidefinite: a negative eigenvalue
                    # (noise larger than the signal in a direction) is none
                    ev, evec = np.linalg.eigh(g_hs)
                    g_hs = (evec * np.maximum(ev, 0.0)[:, None, :]) @ np.conj(
                        np.swapaxes(evec, -1, -2))
                if fb.precoding == "noncodebook":
                    v = ue_precoders(gram(h_true), n_u)            # UE side, CSI-RS
                    pre = select_noncodebook(g_hs, v, psd_ref, max_rank)
                else:
                    pre = select_precoder(g_hs, psd_ref, max_rank, fb.precoding,
                                          fb.coherence, fb.full_power)
                sinr = sinr_from_gram(g_hs, pre.w, psd_ref)        # (F, r)
                se = np.log2(1 + sinr).mean(axis=1)                # per point, per layer
                eff = np.array([2 ** se[rbg_mask[b]].mean() - 1 for b in range(n_rbg)])
                coh = ("full" if fb.precoding != "codebook"
                       else _coherence_of(n_u, pre.rank, pre.tpmi))
                rep = dict(rank=pre.rank, w=pre.w, eff=eff, psd_ref=psd_ref, coh=coh)
                if fb.mu_mimo:
                    mu_rank = min(max_rank, fb.mu_max_rank)
                    if pre.rank <= mu_rank:
                        mpre = pre
                    elif fb.precoding == "noncodebook":
                        mpre = select_noncodebook(g_hs, v, psd_ref, mu_rank)
                    else:
                        mpre = select_precoder(g_hs, psd_ref, mu_rank, fb.precoding,
                                               fb.coherence, fb.full_power)
                    rep["mu"] = dict(rank=mpre.rank, w=mpre.w, g=hs @ mpre.w,
                                     coh=coh if mpre is pre else (
                                         "full" if fb.precoding != "codebook"
                                         else _coherence_of(n_u, mpre.rank, mpre.tpmi)))
                pending.append((slot + fb.srs_delay_slots, u, rep))
        keep = []
        for item in pending:
            if item[0] <= slot:
                report[item[1]] = item[2]
            else:
                keep.append(item)
        pending = keep

        # 2. scheduling
        txs = []                                                    # transmissions
        busy = np.zeros(n_ue, bool)
        free = np.ones((n_cells, n_rbg), bool)
        for tb in cont:                     # coverage TBs in their next slot
            free[tb["cell"], tb["rbgs"]] = False
            busy[tb["ue"]] = True
            txs.append(tb)
        cont = []
        still = []
        for tb in harq:
            if tb["due"] <= slot and free[tb["cell"], tb["rbgs"]].all() and not busy[tb["ue"]]:
                free[tb["cell"], tb["rbgs"]] = False
                busy[tb["ue"]] = True
                if tb.get("cov"):
                    tb["lost"] = lost
                txs.append(tb)
            else:
                still.append(tb)
        harq = still
        for c in range(n_cells):
            cand = [u for u in served[c]
                    if report[u] is not None and not busy[u] and has_data[u]]
            if not cand or not free[c].any():
                continue
            need = ({u: float(unsched[u]) for u in cand} if ftp else None)
            alloc = _pf_allocate(cand, free[c], report, pf_avg, rb_per_rbg, psd_mw,
                                 fb.max_ues_per_slot, need, n_re_slot, se_cap if ftp else 0.0)
            groups = [[(u, rbgs, None)] for u, rbgs in alloc.items()]
            if fb.mu_mimo:
                for u in alloc:
                    busy[u] = True
                groups = [_mu_pair(grp[0][0], grp[0][1], served[c][has_data[served[c]]],
                                   busy, report, pf_avg,
                                   rb_per_rbg, rbg_mask, psd_mw, fb) for grp in groups]
            for grp in groups:
                for u, rbgs, sinr_db_mu in grp:
                    rep = report[u]
                    m_rb = int(rb_per_rbg[rbgs].sum())
                    _, psd_before = psd_mw(u, m_rb)
                    tpc(u, m_rb)                             # TPC in this grant
                    p_dbm, psd = psd_mw(u, m_rb)
                    at_max[u] = p_dbm >= p_cmax - 1e-9
                    at_min[u] = p_dbm <= pc.p_min_dbm
                    if sinr_db_mu is None:                  # SU
                        q = psd / rep["psd_ref"]
                        sinr_db = 10 * np.log10(np.maximum(rep["eff"][rbgs] * q, 1e-6))
                        rank, w, l_a, coh = rep["rank"], rep["w"], la, rep["coh"]
                    else:                                   # co-scheduled
                        sinr_db = sinr_db_mu + 10 * np.log10(psd / psd_before)
                        mrep = rep["mu"]
                        rank, w, l_a, coh = mrep["rank"], mrep["w"], la_mu, mrep["coh"]
                    lin = 10 ** (np.asarray(sinr_db) / 10)
                    pred_db = 10 * np.log10(max(2 ** np.mean(np.log2(1 + lin)) - 1, 1e-9))
                    if (cov is not None and sinr_db_mu is None
                            and pred_db < fb.coverage_sinr_db):
                        mcs = cov.select_mcs(10 ** ((pred_db - la_cov.offset[u]) / 10),
                                             m_rb, speed_kmh[u], lost)
                        tb = cov.new_tb(mcs, m_rb, lost)
                        tb.update(ue=u, cell=c, rbgs=np.asarray(rbgs), rank=1, w=w,
                                  w_per_f=False, info=mcs_tables.get_mcs(mcs, cov_mcs_table),
                                  ntx=0, due=slot, psd=psd, p_dbm=p_dbm, loop=la_cov)
                        cov_ue[u] = True
                        if meas:
                            cov_tbs.append(tb["bits"])
                            cov_rbs.append(m_rb)
                    else:
                        tb = make_tb(l_a, u, c, rank, w, False, sinr_db, np.asarray(rbgs),
                                     rb_per_rbg, n_re_slot, fb.mcs_table, slot,
                                     psd=psd, p_dbm=p_dbm, loop=l_a, tbs_re=n_re_slot)
                    busy[u] = True
                    if ftp:
                        tb["payload"] = int(min(tb["bits"], unsched[u]))
                        unsched[u] -= tb["payload"]
                    txs.append(tb)
                    n_limited += p_dbm >= p_cmax - 1e-9
                    rank_log.append(tb["rank"])
                    mcs_log.append(tb["info"].index)
                    rb_log.append(m_rb)
                    coh_log.append(coh)
                    grp_log.append(len(grp))
                    if meas:
                        p_sum[u] += p_dbm
                        p_cnt[u] += 1

        # 3. interference at every gNB and decoding.  r_cov: other-cell
        #    interference plus noise (what the gNB tracks); own: the cell's
        #    own co-scheduled UEs (MU-MIMO), each removed from its own R
        r_cov = np.zeros((n_cells, n_f, n_s, n_s), complex)
        own = np.zeros((n_cells, n_f, n_s, n_s), complex)
        white = np.zeros((n_cells, n_f))
        groups = [[] for _ in range(n_cells)]
        own_g = [[] for _ in range(n_cells)]
        for tb in txs:
            u = tb["ue"]
            fm = rbg_mask[tb["rbgs"]].any(axis=0)
            amp_w = np.sqrt(tb["psd"]) * tb["w"]
            for j in range(k + 1):
                c = cells[u, j]
                g = np.zeros((n_f, n_s, tb["rank"]), complex)
                g[fm] = h[u, j][fm] @ amp_w
                (own_g if j == 0 else groups)[c].append(g)
                if j == 0:
                    tb["_g"] = g
            white += np.outer(white_gain[:, u] * tb["psd"], fm)   # 0 on explicit cells
        for c in range(n_cells):
            if groups[c]:
                x = np.concatenate(groups[c], axis=-1)
                r_cov[c] = x @ np.conj(np.swapaxes(x, -1, -2))
            if len(own_g[c]) > 1:
                x = np.concatenate(own_g[c], axis=-1)
                own[c] = x @ np.conj(np.swapaxes(x, -1, -2))
        r_cov += (1.0 + white)[..., None, None] * np.eye(n_s)
        iot_now = np.real(np.trace(r_cov, axis1=-2, axis2=-1)).mean(axis=1) / n_s
        r_avg = (1 - fb.iot_forget) * r_avg + fb.iot_forget * r_cov
        if meas:
            iot_log.append(iot_now)
        dmrs_sinr = (_dmrs_receiver(txs, r_cov, rbg_mask, rbg_f, rb_per_rbg, fb, drng, cov)
                     if fb.dmrs_estimation == "lmmse" else {})
        for tb in txs:
            u, c = tb["ue"], tb["cell"]
            fm = np.nonzero(rbg_mask[tb["rbgs"]].any(axis=0))[0]
            g_self = tb.pop("_g")[fm]
            if id(tb) in dmrs_sinr:
                sinr_rx = dmrs_sinr[id(tb)]
            else:                    # ideal (coverage TBs: see _dmrs_receiver)
                r_u = r_cov[c][fm]
                if len(own_g[c]) > 1:
                    r_u = r_u + own[c][fm] - g_self @ np.conj(np.swapaxes(g_self, -1, -2))
                g = whitening(r_u) @ g_self
                sinr_rx = mmse_sinr(g)
            if tb.get("cov"):
                cov.add_part(tb, np.maximum(sinr_rx[:, 0], 0.0), nrb_f[fm].astype(float),
                             speed_kmh[u])
                if tb["part"] < cov.n_slots:
                    cont.append(tb)                    # decoded after its last slot
                    continue
                first = tb["ntx"] == 0
                ok = bool(rng.random() > cov.finish(tb))
                if meas:
                    cov_first += first
                    cov_nack += first and not ok
                    cov_lost += (not ok) and tb["ntx"] >= fb.harq_max_tx
            else:
                first = tb["ntx"] == 0
                # a retransmission on fewer (more) REs than the TB was sized for
                # repeats only a part of its bits (some of them twice)
                ok = decode_tb(tb, None, fm, rbg_f, nrb_f, rng,
                               sinr=sinr_rx * (n_re_slot / tb["tbs_re"]))
            if first and not tb.get("cov"):
                # gNB PUSCH SINR measurement (DM-RS): the sum over layers of
                # the post-IRC SINR, averaged over the band, which tracks the
                # received power whatever the rank
                rx_db = 10 * np.log10(max(np.maximum(sinr_rx, 0).sum(axis=-1).mean(), 1e-6))
                if meas:
                    s_sum[u] += rx_db
                    s_cnt[u] += 1
                m_db = rx_db - 10 * np.log10(tb["psd"])          # per mW/RE
                sinr_norm[u] = (m_db if np.isnan(sinr_norm[u]) else
                                (1 - pc.tpc_filter) * sinr_norm[u] + pc.tpc_filter * m_db)
            if first:
                n_first += 1
                n_nack += not ok
                tb["loop"].update(u, ok)
            if ok:
                if ftp:
                    _deliver(files[u], tb["payload"], (slot + 1) * t_slot, upt)
                    if meas:
                        bits[u] += tb["payload"]
                elif meas:
                    bits[u] += tb["bits"]
            elif tb["ntx"] < fb.harq_max_tx:
                tb["due"] = slot + fb.harq_rtt_slots
                harq.append(tb)
        if meas:
            used = np.zeros((n_cells, n_rbg), bool)
            for tb in txs:
                used[tb["cell"], tb["rbgs"]] = True
            ru_used += used.sum()
            ru_all += used.size
        rate = np.zeros(n_ue)
        for tb in txs:
            if tb["ntx"] == 1 and tb.get("part", 0) == 0:   # not mid-transmission
                rate[tb["ue"]] += tb["bits"]
        pf_avg += (rate - pf_avg) / fb.pf_window_slots

    t_meas = (fb.n_slots - fb.warmup_slots) * t_slot
    tput = bits / t_meas
    bw = base.channel_bandwidth_hz or car.occupied_bandwidth_hz
    ranks = np.array(rank_log) if rank_log else np.zeros(1)
    coh = np.array(coh_log)
    return ULFullBufferResult(
        ue_throughput_bps=tput, ue_se=tput / bw, cell_se=float(tput.sum() / (n_cells * bw)),
        bler_first=n_nack / max(n_first, 1), mean_rank=float(ranks.mean()),
        rank_hist=tuple(float(np.mean(ranks == r)) for r in range(1, 5)),
        mean_mcs=float(np.mean(mcs_log)) if mcs_log else 0.0,
        mean_rbs=float(np.mean(rb_log)) if rb_log else 0.0,
        tx_power_dbm=np.where(p_cnt > 0, p_sum / np.maximum(p_cnt, 1), np.nan),
        power_limited=n_limited / max(len(rank_log), 1),
        iot_db=10 * np.log10(np.mean(iot_log, axis=0)) if iot_log else np.zeros(n_cells),
        serving_cell=serving, coupling_loss_db=d.coupling_loss_db, bandwidth_hz=bw,
        n_cells=n_cells,
        tpmi_coherence=tuple(float(np.mean(coh == x)) if coh.size else 0.0
                             for x in ("non", "partial", "full")),
        mean_group_size=float(np.mean(grp_log)) if grp_log else 1.0,
        mu_fraction=float(np.mean(np.array(grp_log) > 1)) if grp_log else 0.0,
        resource_utilization=ru_used / max(ru_all, 1),
        file_upt_bps=np.array(upt if ftp else []), files_counted=n_counted if ftp else 0,
        files_open=sum(f[2] for fl in files for f in fl) if ftp else 0,
        tpc_f_db=f_cl.copy(),
        pusch_sinr_db=np.where(s_cnt > 0, s_sum / np.maximum(s_cnt, 1), np.nan),
        coverage_ue=cov_ue, coverage_tx=cov_first,
        coverage_bler_first=cov_nack / max(cov_first, 1),
        coverage_residual=cov_lost / max(cov_first, 1),
        coverage_mean_tbs=float(np.mean(cov_tbs)) if cov_tbs else 0.0,
        coverage_mean_rbs=float(np.mean(cov_rbs)) if cov_rbs else 0.0,
        tpc_cmd_hist=tuple(float(np.mean(np.array(tpc_log) == x)) if tpc_log else 0.0
                           for x in sorted(set((-4.0, -1.0, 0.0, 1.0, 3.0, 4.0)))))


def _deliver(files: list, n_bits: int, t_s: float, upt: list) -> None:
    """Credit n_bits acknowledged bits to the UE's files, first in first
    out; a counted file that completes adds its UPT."""
    while n_bits > 0 and files:
        f = files[0]
        take = min(n_bits, f[1])
        f[1] -= take
        n_bits -= take
        if f[1] == 0:
            if f[2]:
                upt.append(f[3] / max(t_s - f[0], 1e-9))
            files.pop(0)


def _coherence_of(n_ports: int, rank: int, tpmi: int) -> str:
    from ..phy.codebook_ul import codebook
    return codebook(n_ports, rank)[tpmi].coherence


def _mu_pair(u0, rbgs, served, busy, report, pf_avg, rb_per_rbg, rbg_mask, psd_mw, fb):
    """Co-schedule partners with UE ``u0`` on its RBGs: greedily add the
    served, idle UE that raises the estimated sum of PF metrics most, until
    none does or a limit is reached.  The estimate is the joint MMSE SINR of
    every layer of the group on the SRS-based whitened channels (the other
    cells' interference as averaged by the gNB).  Returns [(u, rbgs,
    sinr_db per RBG or None for SU)]."""
    fsel = np.flatnonzero(rbg_mask[rbgs].any(axis=0))
    m_rb = int(rb_per_rbg[rbgs].sum())
    rbg_of = np.argmax(rbg_mask[rbgs][:, fsel], axis=0)        # RBG (of rbgs) per point

    def psd_of(u):
        return psd_mw(u, m_rb)[1]

    def su_util(u):
        rep = report[u]
        q = psd_of(u) / rep["psd_ref"]
        return rep["rank"] * np.log2(1 + rep["eff"][rbgs] * q).sum() / pf_avg[u]

    def group_eval(members):
        gs = [np.sqrt(psd_of(u)) * report[u]["mu"]["g"][fsel] for u in members]
        sinr = mmse_sinr(np.concatenate(gs, axis=-1))          # (Fsel, L)
        util, per = 0.0, []
        i = 0
        for u, g in zip(members, gs):
            r = g.shape[-1]
            se = np.log2(1 + sinr[:, i:i + r]).mean(axis=1)    # per point
            i += r
            eff = np.array([2 ** se[rbg_of == b].mean() - 1 for b in range(len(rbgs))])
            util += r * np.log2(1 + eff).sum() / pf_avg[u]
            per.append(10 * np.log10(np.maximum(eff, 1e-6)))
        return util, per

    if "mu" not in report[u0]:
        return [(u0, rbgs, None)]
    best_util, members, per = su_util(u0), [u0], None
    layers = report[u0]["mu"]["rank"]
    while len(members) < fb.mu_max_ues:
        pick = None
        for v in served:
            if busy[v] or v in members or report[v] is None or "mu" not in report[v]:
                continue
            if layers + report[v]["mu"]["rank"] > fb.mu_max_layers:
                continue
            util, p = group_eval(members + [v])
            if util > best_util * (1 + 1e-9):
                best_util, pick, best_per = util, v, p
        if pick is None:
            break
        members.append(pick)
        busy[pick] = True
        layers += report[pick]["mu"]["rank"]
        per = best_per
    if per is None:
        return [(u0, rbgs, None)]
    return [(u, rbgs, p) for u, p in zip(members, per)]


def _dmrs_receiver(txs, r_cov, rbg_mask, rbg_f, rb_per_rbg, fb, rng, cov=None) -> dict:
    """Post-combining SINR (F_tb, r) per transmission, keyed by id(tb), of a
    receiver that knows the channels (and, with ``dmrs_covariance`` 'sample',
    the interference covariance) from the DM-RS only.

    Coverage-mode TBs (``cov``, their CoverageLink) get no channel error here:
    ``CoverageLink.symbol_sinr`` applies the error of the scheme's own DM-RS
    pattern, and a second one would count it twice.  That error was fitted with
    a known covariance, so the covariance estimate does apply to them, from the
    DM-RS symbols the scheme has in this slot."""
    if fb.dmrs_covariance == "ideal":
        txs = [tb for tb in txs if not tb.get("cov")]
    n_avg = fb.dmrs_re_per_rb * fb.dmrs_avg_rb
    n_f, n_rx = r_cov.shape[1], r_cov.shape[-1]
    out = {}
    for c in sorted({tb["cell"] for tb in txs}):
        mine = [tb for tb in txs if tb["cell"] == c]
        linv = whitening(r_cov[c])
        est, layers = [], np.zeros(len(rb_per_rbg))
        n_re = np.full(len(rb_per_rbg), float(fb.dmrs_re_per_rb))    # DM-RS REs per RB
        err = np.zeros(n_f)                                # sum of c_l per point
        for tb in mine:
            on = rbg_mask[tb["rbgs"]].any(axis=0)
            g = linv[on] @ tb["_g"][on]
            if tb.get("cov"):
                ghat, var = g, 0.0
                n_re[tb["rbgs"]] = cov.dmrs_re_per_rb(tb["part"])
            else:
                ghat, var = lmmse_estimate(g, n_avg, rng)
            est.append((on, g, ghat))
            err[on] += var
            layers[tb["rbgs"]] += tb["rank"]
        r_hat = None
        if fb.dmrs_covariance == "sample":
            # DM-RS REs of the RBG less the dimensions spent on the channels
            n_s = rb_per_rbg * (n_re - layers / fb.dmrs_avg_rb)
            r_hat = sample_covariance(linv, r_cov[c], rbg_f, n_s,
                                      fb.dmrs_cov_loading, rng)
        for i, tb in enumerate(mine):
            on, g, ghat = est[i]
            co = [[], []]                    # co-scheduled layers: true, estimated
            for j, (on_j, *gs) in enumerate(est):
                if j != i and (on & on_j).any():
                    for lst, x in zip(co, gs):
                        full = np.zeros((n_f, n_rx, x.shape[-1]), complex)
                        full[on_j] = x
                        lst.append(full[on])
            co = [np.concatenate(x, axis=-1) if x else None for x in co]
            out[id(tb)] = estimated_sinr(g, ghat, 1.0 + err[on], *co,
                                         r_hat_w=None if r_hat is None else r_hat[on])
    return out


def _pf_allocate(cand, free, report, pf_avg, rb_per_rbg, psd_mw, max_ues=0, need=None,
                 n_re=0, se_cap=0.0):
    """Power-aware PF: RBG by RBG, the UE with the largest gain in
    sum_b rank log2(1 + eff_b q(n)) / R_avg, where q(n) is its PSD on n RBs
    relative to its reference PSD (falls once the UE is power limited).
    ``need`` (FTP): per UE, the bits in its buffer; a UE whose allocation
    already carries them at its estimated rate (``_carried``) takes no more
    RBGs."""
    alloc = {u: [] for u in cand}
    n_rb = {u: 0 for u in cand}

    def utility(u, rbgs, m):
        if not rbgs:
            return 0.0
        rep = report[u]
        _, psd = psd_mw(u, m)
        q = psd / rep["psd_ref"]
        return rep["rank"] * np.log2(1 + rep["eff"][rbgs] * q).sum()

    cur = {u: 0.0 for u in cand}
    for b in np.flatnonzero(free):
        best, best_gain, best_val = None, 0.0, 0.0
        n_users = sum(1 for u in cand if alloc[u])
        for u in cand:
            if max_ues and not alloc[u] and n_users >= max_ues:
                continue
            if need is not None and alloc[u] and _carried(
                    report[u], alloc[u], n_rb[u], rb_per_rbg, psd_mw, u,
                    n_re, se_cap) >= need[u]:
                continue
            val = utility(u, alloc[u] + [b], n_rb[u] + rb_per_rbg[b])
            gain = (val - cur[u]) / pf_avg[u]
            if gain > best_gain:
                best, best_gain, best_val = u, gain, val
        if best is not None:
            alloc[best].append(int(b))
            n_rb[best] += int(rb_per_rbg[b])
            cur[best] = best_val
    return {u: np.array(r) for u, r in alloc.items() if r}


def _carried(rep, rbgs, m, rb_per_rbg, psd_mw, u, n_re, se_cap):
    """Estimated bits an allocation carries: per RBG, rank x min(log2(1 +
    SINR), peak bit/RE of the MCS table) x REs."""
    _, psd = psd_mw(u, m)
    se = np.minimum(np.log2(1 + rep["eff"][rbgs] * psd / rep["psd_ref"]), se_cap)
    return float((rep["rank"] * se * n_re * rb_per_rbg[rbgs]).sum())


# ----------------------------------------------------------------------------
# multi-drop driver
# ----------------------------------------------------------------------------

def _worker(args):
    cfg, fb, seed, i = args
    return run_ul_full_buffer_drop(cfg, fb, np.random.default_rng([seed, i]))


def run_ul_full_buffer(cfg: ULScenarioConfig, fb: ULFullBufferConfig, n_drops: int,
                       seed: int = 1, n_jobs: int = 1) -> dict:
    res = parallel_map(_worker, [(cfg, fb, seed, i) for i in range(n_drops)], n_jobs)
    return aggregate(res)


def aggregate(res: list) -> dict:
    ue_se = np.concatenate([r.ue_se for r in res])
    p = np.concatenate([r.tx_power_dbm for r in res])
    out = {
        "drops": res,
        "ue_se": ue_se,
        "cell_se": float(np.mean([r.cell_se for r in res])),
        "ue_se_p5": float(np.percentile(ue_se, 5)),
        "ue_se_p50": float(np.percentile(ue_se, 50)),
        "bler_first": float(np.mean([r.bler_first for r in res])),
        "mean_rank": float(np.mean([r.mean_rank for r in res])),
        "rank_hist": np.mean([r.rank_hist for r in res], axis=0).tolist(),
        "mean_mcs": float(np.mean([r.mean_mcs for r in res])),
        "mean_rbs": float(np.mean([r.mean_rbs for r in res])),
        "tx_power_dbm_p50": float(np.nanpercentile(p, 50)) if np.isfinite(p).any() else float("nan"),
        "power_limited": float(np.mean([r.power_limited for r in res])),
        "iot_db_p50": float(np.median(np.concatenate([r.iot_db for r in res]))),
        "tpmi_coherence": np.mean([r.tpmi_coherence for r in res], axis=0).tolist(),
        "mean_group_size": float(np.mean([r.mean_group_size for r in res])),
        "mu_fraction": float(np.mean([r.mu_fraction for r in res])),
        "tx_power_dbm_p5": float(np.nanpercentile(p, 5)) if np.isfinite(p).any() else float("nan"),
        "tx_power_dbm_p95": float(np.nanpercentile(p, 95)) if np.isfinite(p).any() else float("nan"),
    }
    sm = np.concatenate([r.pusch_sinr_db for r in res])
    if np.isfinite(sm).any():
        out.update(pusch_sinr_db_p5=float(np.nanpercentile(sm, 5)),
                   pusch_sinr_db_p50=float(np.nanpercentile(sm, 50)),
                   pusch_sinr_db_p95=float(np.nanpercentile(sm, 95)))
    f = np.concatenate([r.tpc_f_db for r in res])
    if f.size and np.any(f != 0):
        out.update(tpc_f_db_p5=float(np.percentile(f, 5)),
                   tpc_f_db_p50=float(np.percentile(f, 50)),
                   tpc_f_db_p95=float(np.percentile(f, 95)),
                   tpc_cmd_hist=np.mean([r.tpc_cmd_hist for r in res], axis=0).tolist())
    cu = np.concatenate([r.coverage_ue for r in res])
    if cu.size and cu.any():
        n_tx = sum(r.coverage_tx for r in res)
        w = [r.coverage_tx / max(n_tx, 1) for r in res]
        out.update(
            coverage_ue_share=float(cu.mean()),
            coverage_ue_se_mean=float(ue_se[cu].mean()),
            coverage_ue_se_p5=float(np.percentile(ue_se[cu], 5)),
            coverage_ue_se_p50=float(np.percentile(ue_se[cu], 50)),
            coverage_bler_first=float(np.dot(w, [r.coverage_bler_first for r in res])),
            coverage_residual=float(np.dot(w, [r.coverage_residual for r in res])),
            coverage_mean_tbs=float(np.dot(w, [r.coverage_mean_tbs for r in res])),
            coverage_mean_rbs=float(np.dot(w, [r.coverage_mean_rbs for r in res])))
    upt = np.concatenate([r.file_upt_bps for r in res])
    out["resource_utilization"] = float(np.mean([r.resource_utilization for r in res]))
    if any(r.files_counted for r in res):
        out.update(file_upt_bps=upt, files_counted=int(sum(r.files_counted for r in res)),
                   files_open=int(sum(r.files_open for r in res)),
                   upt_mean_mbps=float(upt.mean() / 1e6) if upt.size else 0.0,
                   upt_p5_mbps=float(np.percentile(upt, 5) / 1e6) if upt.size else 0.0,
                   upt_p50_mbps=float(np.percentile(upt, 50) / 1e6) if upt.size else 0.0)
    return out

"""Coverage-mode PUSCH in the slot loop: one slot, PUSCH repetition over
two slots, a Rel-17 TB over multiple slots (TBoMS) or a 28-symbol long
PUSCH, with the MIB link-to-system abstraction of :mod:`ulsls.lls.l2s`.

A UE in coverage mode sends one transport block per grant with one of the
link-level schemes of :func:`ulsls.lls.long_pusch.standard_schemes`
(QPSK, DFT-s-OFDM, one layer).  The grant holds the same RBGs in each slot
the scheme spans.  In every slot the engine hands this module the post-IRC
SINR of the UE's frequency points against the interference actually
scheduled in that slot; the module turns it into the SINR of each data
symbol:

* DM-RS channel estimation: the LMMSE error variance m_l of data symbol l
  (time / frequency Wiener filters of the scheme's DM-RS pattern and
  estimation window, at the UE's speed and its SNR per receive antenna,
  :func:`ulsls.lls.long_pusch.ce_filters`) degrades the SINR to
  s (1 - m') / (1 + m' s / N_rx) with m' = lambda m; lambda = 1.75 is
  fitted to the bit-true link simulator (it absorbs the mismatch of a
  noisy estimate that the variance alone does not capture);
  this is the only channel estimation error of a coverage-mode TB; the
  engine's DM-RS receiver model (``dmrs_estimation``) leaves it out, and only
  its covariance estimate (``dmrs_covariance``) lowers the SINR handed over;
* DFT-s-OFDM: the SINR of every data symbol of an OFDM symbol is the
  unbiased MMSE-FDE value mu / (1 - mu), mu the mean of s / (1 + s) over
  the allocation.

The symbols' bits are mapped to the LDPC circular buffer with the TS 38.212
rate matching of the scheme's RVs, the mutual information per payload bit
is accumulated, and the TB is decoded (one Bernoulli draw) after the
transmission's last slot.  A HARQ retransmission sends the whole scheme
again with the next RVs of {0, 2, 3, 1}, and adds to the same buffer (a
long PUSCH or a TBoMS uses one RV per transmission, repetition one per slot).

Link adaptation picks the QPSK MCS (table 3, MCS 0-14) with the largest TBS
whose predicted BLER, at the SRS-predicted SINR minus the UE's OLLA offset,
is within the target.  The TBS follows TS 38.214 for the scheme's data REs:
one slot for one-slot PUSCH and repetition, N = 2 slots for TBoMS (N_info
scales with N, clause 6.1.4.2), all 28 symbols for the long PUSCH.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from nrdlsim import mcs_tables, tbs as tbs_mod

from ..lls import nr_ldpc as L
from ..lls.l2s import bit_mi, cb_bler
from ..lls.long_pusch import LinkConfig, PUSCHScheme, ce_filters, channel_batch, standard_schemes

RV_SEQ = (0, 2, 3, 1)
# scale lambda of the LMMSE error variance in the abstraction's SINR,
# fitted to the bit-true link simulator (examples/long_pusch_l2s_validation.py,
# docs/results-long-pusch.md): the analytic error variance alone leaves the
# abstraction 0.5 dB optimistic; 1.75 x it removes the mean bias
CE_WEIGHT = 1.75
# MCS table 3 (low spectral efficiency, TS 38.214 Table 5.1.3.1-3), QPSK
# entries 0-14 (R = 30/1024 ... 602/1024): low enough that every scheme can
# fit a TB to a deep-edge UE (table 1 stops at R = 120/1024, and the long
# PUSCH's smallest TBS would then be twice repetition's)
MCS_TABLE = 3
MAX_MCS = 14


def scheme_by_name(name: str) -> PUSCHScheme:
    for s in standard_schemes():
        if s.name == name:
            return s
    raise ValueError(f"unknown scheme {name!r}")


class CoverageLink:
    """Per-scheme tables and the TB life cycle of coverage-mode PUSCH."""

    def __init__(self, scheme: str, n_rx: int, scs_hz: float, carrier_hz: float,
                 target_bler: float = 0.1, ce_weight: float = CE_WEIGHT):
        self.sc = scheme_by_name(scheme)
        if self.sc.total_symbols % 14:
            raise ValueError("schemes must span whole slots")
        self.n_slots = self.sc.total_symbols // 14
        self.n_rx = n_rx
        self.scs_hz = scs_hz
        self.carrier_hz = carrier_hz
        self.target = target_bler
        self.ce_weight = ce_weight
        ds = self.sc.data_symbols()                    # (occ, n) absolute
        self.n_data_occ = ds.shape[1]
        # slots (occasions) whose data REs set the TBS and share one RV
        self.n_tb_occ = self.sc.n_occasions if self.sc.tboms else 1
        # per slot: (absolute symbol, occasion, index within the occasion)
        self.slot_syms = [[(int(l), o, i) for o in range(ds.shape[0])
                           for i, l in enumerate(ds[o]) if l // 14 == j]
                          for j in range(self.n_slots)]
        dm = self.sc.dmrs_symbols().ravel()
        self.n_dmrs_part = [int(np.sum(dm // 14 == j)) for j in range(self.n_slots)]
        self._mse_cache = {}

    # --- resources --------------------------------------------------------

    def tbs(self, mcs: int, m_rb: int) -> int:
        info = mcs_tables.get_mcs(mcs, MCS_TABLE)
        return tbs_mod.compute_tbs(12 * self.n_data_occ * self.n_tb_occ, m_rb,
                                   info.modulation_order,
                                   info.target_code_rate, 1)

    def dmrs_re_per_rb(self, slot_part: int) -> int:
        """REs per RB of the DM-RS symbols (type 1, no data in them) in part
        ``slot_part``: the samples of a covariance estimate from that slot."""
        return 12 * self.n_dmrs_part[slot_part]

    def e_occ(self, m_rb: int) -> int:
        """Coded bits per occasion (QPSK)."""
        return 2 * 12 * m_rb * self.n_data_occ

    @lru_cache(maxsize=4096)
    def code(self, tbs: int, m_rb: int):
        """(CodeParams, C, E per CB per occasion)."""
        e = self.e_occ(m_rb)
        cp = L.code_params(tbs, tbs / (e * self.n_tb_occ))
        e_cb = 2 * (e // (2 * cp.c))
        return cp, cp.c, e_cb

    @lru_cache(maxsize=8192)
    def indices(self, tbs: int, m_rb: int, rv: int, n_prev: int = 0):
        cp, c, e_cb = self.code(tbs, m_rb)
        return L.rate_match_indices(cp, e_cb, rv, 2, n_prev)

    def rv(self, n_tx: int, occ: int) -> int:
        if self.sc.rv == (0,):
            return 0
        if self.sc.tboms:
            return RV_SEQ[n_tx % 4]
        return RV_SEQ[(n_tx * self.sc.n_occasions + occ) % 4]

    # --- channel estimation -------------------------------------------------

    def mse(self, speed_kmh: float, snr_ant_db: float) -> np.ndarray:
        """(total symbols,) mean LMMSE error variance per symbol."""
        key = (round(speed_kmh, 1), round(float(np.clip(snr_ant_db, -25, 30)) * 2) / 2)
        if key not in self._mse_cache:
            cfg = LinkConfig(n_prb=4, scs_khz=self.scs_hz / 1e3,
                             carrier_hz=self.carrier_hz, speed_kmh=key[0])
            ch = _tdl_stats(cfg)
            f = ce_filters(cfg, self.sc, ch, 10 ** (-key[1] / 10))
            self._mse_cache[key] = f.mse.mean(axis=1)
        return self._mse_cache[key]

    # --- per-slot SINR --------------------------------------------------------

    def symbol_sinr(self, sinr_f: np.ndarray, w_f: np.ndarray, slot_part: int,
                    speed_kmh: float) -> list:
        """SINR of each data symbol the UE sends in part ``slot_part`` of the
        transmission: [(occasion, index, sinr)], from the post-IRC SINR
        ``sinr_f`` of its frequency points (weights ``w_f`` = RBs each)."""
        w = w_f / w_f.sum()
        snr_ant = 10 * np.log10(max(float(np.dot(w, sinr_f)) / self.n_rx, 1e-6))
        m = self.mse(speed_kmh, snr_ant)
        out = []
        for l, o, i in self.slot_syms[slot_part]:
            ml = min(self.ce_weight * m[l], 0.95)
            s = sinr_f * (1 - ml) / (1 + ml * sinr_f / self.n_rx)
            mu = float(np.dot(w, s / (1 + s)))
            out.append((o, i, mu / max(1 - mu, 1e-9)))
        return out

    # --- TB life cycle ---------------------------------------------------------

    def new_tb(self, mcs: int, m_rb: int) -> dict:
        tbs = self.tbs(mcs, m_rb)
        cp, c, e_cb = self.code(tbs, m_rb)
        return dict(cov=True, mcs=mcs, bits=tbs, m_rb=m_rb, cov_ntx=0, part=0,
                    acc=np.zeros(cp.n), sym=[])

    def add_part(self, tb: dict, sinr_f, w_f, speed_kmh: float) -> None:
        tb["sym"].extend(self.symbol_sinr(sinr_f, w_f, tb["part"], speed_kmh))
        tb["part"] += 1

    def finish(self, tb: dict) -> float:
        """After the last slot of a transmission: put its bits into the
        buffer and return the TB BLER."""
        tbs, m_rb = tb["bits"], tb["m_rb"]
        cp, c, e_cb = self.code(tbs, m_rb)
        bits_sym = 2 * 12 * m_rb
        for o in range(self.sc.n_occasions):
            snr = np.zeros(self.n_data_occ)
            for oo, i, s in tb["sym"]:
                if oo == o:
                    snr[i] = s
            per_bit = np.repeat(snr, bits_sym)
            # code block 0 is representative: CB c holds bits [c E_cb, ...)
            idx = self.indices(tbs, m_rb, self.rv(tb["cov_ntx"], o),
                               o * e_cb if self.sc.tboms else 0)
            np.add.at(tb["acc"], idx, per_bit[:e_cb])
        tb["sym"] = []
        tb["part"] = 0
        tb["cov_ntx"] += 1
        tb["ntx"] = tb.get("ntx", 0) + 1
        e_tot = e_cb * self.sc.n_occasions * tb["cov_ntx"]
        rho = bit_mi(tb["acc"]).sum() / cp.k_prime
        p_cb = cb_bler(rho, cp.k_prime, cp.k_prime / e_tot)
        return 1.0 - (1.0 - p_cb) ** c

    # --- link adaptation --------------------------------------------------------

    def predict_bler(self, mcs: int, m_rb: int, sinr: float, speed_kmh: float) -> float:
        key = (mcs, m_rb, round(10 * np.log10(max(sinr, 1e-6)) * 4) / 4,
               round(speed_kmh, 1))
        return self._predict(*key)

    @lru_cache(maxsize=200000)
    def _predict(self, mcs, m_rb, sinr_db, speed_kmh):
        tb = self.new_tb(mcs, m_rb)
        s = np.array([10 ** (sinr_db / 10)])
        for _ in range(self.n_slots):
            self.add_part(tb, s, np.ones(1), speed_kmh)
        return self.finish(tb)

    def select_mcs(self, sinr: float, m_rb: int, speed_kmh: float) -> int:
        best = 0
        for mcs in range(MAX_MCS + 1):
            if self.predict_bler(mcs, m_rb, sinr, speed_kmh) <= self.target:
                best = mcs
        return best


@lru_cache(maxsize=None)
def _tdl_stats_cached(scs_khz, carrier_hz):
    cfg = LinkConfig(n_prb=1, scs_khz=scs_khz, carrier_hz=carrier_hz)
    _, ch = channel_batch(cfg, 1, np.random.default_rng(0), 1)
    return ch


def _tdl_stats(cfg: LinkConfig):
    """A TDL instance whose delays / powers give the channel statistics."""
    return _tdl_stats_cached(cfg.scs_khz, cfg.carrier_hz)

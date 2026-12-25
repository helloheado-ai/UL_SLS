"""Link-level PUSCH simulator for long PUSCH vs TBoMS vs PUSCH repetition.

One UE, one transmit port, ``n_rx`` gNB receive antennas, a TR 38.901 TDL
channel that evolves over the whole transmission (sum-of-sinusoids Doppler
from :class:`nrdlsim.channel_models.TDLChannel`), and a bit-true NR LDPC
chain (:mod:`ulsls.lls.nr_ldpc`).  A transport block of fixed size is sent
with one of several *schemes* (:class:`PUSCHScheme`) that all occupy the
same PRBs for the same two slots, at the same transmit power per RE:

* **repetition** (PUSCH repetition type A, TS 38.214 6.1.2.1): the TB is
  rate matched to one slot and sent once per slot, with the RV sequence
  {0, 2, 3, 1}; every slot carries its own DM-RS;
* **TBoMS** (Rel-17 TB processing over multiple slots, TS 38.214 6.1.2.1
  and TS 38.212 6.2.5): one TB rate matched over both slots with a single
  RV: the second slot goes on reading the circular buffer where the first
  one stopped.  Each slot keeps its own 14-symbol PUSCH format (DM-RS
  positions, bit interleaver);
* **long PUSCH**: one PUSCH of up to 28 symbols over the two slots, the TB
  rate matched once to all of its data REs (one RV, one circular-buffer
  read, a lower code rate), with its own DM-RS pattern.

Receiver
--------
DM-RS type 1 (comb 2), one port, two CDM groups without data (DM-RS symbols
carry no data, DM-RS EPRE +3 dB over data, TS 38.214 Table 6.2.2-1).  The
channel is estimated by separable 2-D LMMSE: frequency Wiener filtering of
each DM-RS symbol's LS estimates with the channel's frequency correlation,
then time Wiener interpolation over the DM-RS symbols of the estimation
window with Jakes correlation J0(2 pi f_D dt).  The window is one
slot (each slot estimated on its own: Rel-15 repetition, TBoMS) or the
whole transmission (joint estimation: a long PUSCH, or repetition / TBoMS
with Rel-17 DM-RS bundling).  Statistics (power-delay profile, Doppler) are
known to the receiver; ``ideal_ce`` replaces the estimate with the true
channel.

Data: QPSK, DFT-s-OFDM (default; per-subcarrier MMSE equalisation, IDFT,
unbiased SINR mu / (1 - mu)) or CP-OFDM (per-RE MRC).  The channel-
estimation error variance is added to the noise in the equaliser and the
LLRs.  LLRs of all transmissions of the TB are combined in the LDPC
circular buffer (chase or incremental redundancy, whichever the RVs give)
before one decoding.

SNR is the mean received data-RE SNR per receive antenna; it is the same
for every scheme, i.e. the UE transmits at the same (maximum) power on
the same PRBs, so a required-SNR difference is a coupling-loss (MCL)
difference.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Sequence

import numpy as np
from scipy.special import j0

from nrdlsim.channel_models import TDLChannel

from .nr_ldpc import (code_params, decode_bp, derate_match, lifted_code,
                      rate_match_indices)

QM = 2            # QPSK


@dataclass(frozen=True)
class PUSCHScheme:
    """How one TB uses the two slots.

    ``n_occasions`` transmissions of ``n_symbols`` symbols each, back to
    back; ``dmrs`` are the DM-RS symbol indices within one transmission;
    transmission i uses RV ``rv[i % len(rv)]``.  ``joint_ce``: estimate the
    channel jointly over all transmissions (long PUSCH; DM-RS bundling).
    ``tboms``: the ``n_occasions`` slots form one TBoMS: they share the RV
    ``rv[0]`` and slot i continues the circular-buffer read of slot i - 1.

    ``layout``: the symbols in use when they are not the full slots, one (data
    symbols, DM-RS symbols) per transmission, counted from the start of the
    first one (:func:`shorten_for_srs`).  ``breaks``: symbols at which the
    phase continuity ends, so that no channel estimate spans them.
    """

    name: str
    n_symbols: int
    n_occasions: int
    dmrs: tuple
    rv: tuple = (0, 2, 3, 1)
    joint_ce: bool = False
    tboms: bool = False
    layout: tuple = ()
    breaks: tuple = ()

    @property
    def total_symbols(self) -> int:
        return self.n_symbols * self.n_occasions

    def data_symbols(self):
        """Absolute data-symbol indices of each transmission, (occ, n); a list
        of arrays with a ``layout``, whose transmissions can differ in length."""
        if self.layout:
            return [np.array(data) for data, _ in self.layout]
        d = [l for l in range(self.n_symbols) if l not in self.dmrs]
        return np.array([[o * self.n_symbols + l for l in d]
                         for o in range(self.n_occasions)])

    def dmrs_symbols(self):
        """Absolute DM-RS symbols of each transmission, like ``data_symbols``."""
        if self.layout:
            return [np.array(dmrs) for _, dmrs in self.layout]
        return np.array([[o * self.n_symbols + l for l in self.dmrs]
                         for o in range(self.n_occasions)])

    def window(self) -> np.ndarray:
        """(total symbols,) the channel-estimation window of each symbol: one
        transmission, or everything between two ``breaks`` with ``joint_ce``."""
        l = np.arange(self.total_symbols)
        if self.joint_ce:
            return np.searchsorted(np.array(self.breaks, int), l, side="right")
        return l // self.n_symbols

    @property
    def dmrs_overhead(self) -> float:
        return len(self.dmrs) / self.n_symbols


def shorten_for_srs(scheme: PUSCHScheme, lost: Sequence[int],
                    per_slot: bool = False) -> PUSCHScheme:
    """``scheme`` when the last ``lost[j]`` symbols of its slot j carry SRS.

    NR does not rate match a PUSCH around SRS: a UE sends its SRS after the PUSCH
    and its DM-RS (TS 38.214 6.2.1), so the PUSCH allocation of that slot ends
    before the SRS.  Repetition type A and TBoMS apply one symbol allocation to all
    their slots (6.1.2.1), so one SRS slot shortens the others as well;
    ``per_slot`` lifts that and lets every slot lose its own SRS symbols only.  A
    long PUSCH, one allocation over both slots, always loses only those.

    DM-RS stay at the positions of TS 38.211 Table 6.4.1.1.3-3 (mapping type A,
    one single-symbol DM-RS or pos1) for the new length.  The UE sounds in the SRS
    symbols itself.  SRS between two slots of the transmission is another uplink
    transmission between them, which ends the DM-RS bundling window (6.1.7); a gap
    without it does not (up to 13 symbols).
    """
    n = scheme.total_symbols // 14
    lost = [int(x) for x in lost]
    if len(lost) != n or min(lost) < 0 or max(lost) > 4:
        raise ValueError("lost needs 0 to 4 symbols for every slot of the scheme")
    if not any(lost):
        return scheme
    length = [14 - x for x in lost]
    if scheme.n_occasions == n and not per_slot:
        length = [min(length)] * n
    dmrs = scheme.dmrs_symbols().ravel()
    slots = []
    for j in range(n):
        pos = tuple(int(l) % 14 for l in dmrs if l // 14 == j)
        if pos not in ((2,), (2, 11)):
            raise ValueError(f"no shortened format for the DM-RS of {scheme.name!r}")
        if len(pos) == 2:
            pos = (2, 11 if length[j] >= 13 else 9)
        slots.append((tuple(14 * j + l for l in range(length[j]) if l not in pos),
                      tuple(14 * j + l for l in pos)))
    if scheme.n_occasions == 1:
        slots = [tuple(sum((s[i] for s in slots), ()) for i in (0, 1))]
    return replace(scheme, layout=tuple(slots),
                   breaks=tuple(14 * (j + 1) for j in range(n - 1) if lost[j]))


def standard_schemes() -> list:
    """The schemes of the study (two slots of 14 symbols, slot = 0.5 ms).

    PUSCH mapping type A, dmrs-TypeA-Position pos2: one-slot DM-RS at symbol
    2 (additional position pos0) or 2 and 11 (pos1).  The 28-symbol long
    PUSCH patterns: 4 DM-RS at the positions repetition pos1 uses (isolates
    coding and joint estimation from overhead), and 3, 2 or 1 DM-RS spread
    evenly.  TBoMS uses the one-slot DM-RS positions in both slots, with and
    without DM-RS bundling.
    """
    return [
        PUSCHScheme("1 slot, pos1", 14, 1, (2, 11)),
        PUSCHScheme("Rep x2, pos1", 14, 2, (2, 11)),
        PUSCHScheme("Rep x2, pos0", 14, 2, (2,)),
        PUSCHScheme("Rep x2, pos1, bundled", 14, 2, (2, 11), joint_ce=True),
        PUSCHScheme("Rep x2, pos0, bundled", 14, 2, (2,), joint_ce=True),
        PUSCHScheme("Rep x2, pos1, chase", 14, 2, (2, 11), rv=(0,)),
        PUSCHScheme("Long 28, 4 DM-RS", 28, 1, (2, 11, 16, 25), joint_ce=True),
        PUSCHScheme("Long 28, 3 DM-RS", 28, 1, (4, 13, 23), joint_ce=True),
        PUSCHScheme("Long 28, 2 DM-RS", 28, 1, (6, 20), joint_ce=True),
        PUSCHScheme("Long 28, 1 DM-RS", 28, 1, (13,), joint_ce=True),
        PUSCHScheme("TBoMS x2, pos1", 14, 2, (2, 11), tboms=True),
        PUSCHScheme("TBoMS x2, pos0", 14, 2, (2,), tboms=True),
        PUSCHScheme("TBoMS x2, pos1, bundled", 14, 2, (2, 11), joint_ce=True,
                    tboms=True),
        PUSCHScheme("TBoMS x2, pos0, bundled", 14, 2, (2,), joint_ce=True,
                    tboms=True),
    ]


@dataclass
class LinkConfig:
    n_prb: int = 10
    tbs: int = 1064
    scs_khz: float = 30.0
    carrier_hz: float = 3.5e9
    speed_kmh: float = 3.0
    n_rx: int = 4
    tdl: str = "TDL-C"
    delay_spread_ns: float = 300.0
    rx_correlation: str = "low"
    waveform: str = "dfts"          # 'dfts' (DFT-s-OFDM) or 'cp'
    dmrs_boost_db: float = 3.0
    ideal_ce: bool = False
    max_iter: int = 25

    @property
    def n_sc(self) -> int:
        return 12 * self.n_prb

    @property
    def symbol_s(self) -> float:
        return 1e-3 / (14 * self.scs_khz / 15.0)

    @property
    def doppler_hz(self) -> float:
        return self.speed_kmh / 3.6 * self.carrier_hz / 299792458.0


# ----------------------------------------------------------------------------
# channel
# ----------------------------------------------------------------------------

def channel_batch(cfg: LinkConfig, n_symbols: int, rng, batch: int):
    """(H (B, L, K, R), tdl) for ``batch`` independent channel realisations."""
    f = np.arange(cfg.n_sc) * cfg.scs_khz * 1e3
    t = np.arange(n_symbols) * cfg.symbol_s
    out = np.empty((batch, n_symbols, cfg.n_sc, cfg.n_rx), complex)
    ch = None
    for b in range(batch):
        ch = TDLChannel(cfg.tdl, cfg.delay_spread_ns, cfg.doppler_hz, 1,
                        cfg.n_rx, cfg.rx_correlation,
                        rng=np.random.default_rng(rng.integers(2**63)))
        taps = ch.taps(t)[:, :, 0, :]                    # (tap, R, L)
        ph = np.exp(-2j * np.pi * f[:, None] * ch.delays_s[None, :])
        out[b] = np.einsum("kt,trl->lkr", ph, taps)
    return out, ch


# ----------------------------------------------------------------------------
# channel estimation
# ----------------------------------------------------------------------------

@dataclass
class _CEFilters:
    wf: np.ndarray       # (K, P) frequency Wiener filter
    ef: np.ndarray       # (K,) its error variance
    wt: np.ndarray       # (L, D) time weights per data symbol (0 off-window)
    mse: np.ndarray      # (L, K) total estimation-error variance


def _freq_corr(ch: TDLChannel, df_hz: np.ndarray) -> np.ndarray:
    return np.exp(-2j * np.pi * df_hz[..., None] * ch.delays_s) @ ch.powers


def ce_filters(cfg: LinkConfig, scheme: PUSCHScheme, ch: TDLChannel,
               noise_var: float) -> _CEFilters:
    """Separable LMMSE filters of ``scheme`` at noise variance ``noise_var``
    (per RE and antenna, data EPRE = 1)."""
    scs = cfg.scs_khz * 1e3
    k = np.arange(cfg.n_sc)
    p = k[::2]                                        # comb-2 DM-RS REs
    pil_var = noise_var / 10 ** (cfg.dmrs_boost_db / 10)
    r_pp = _freq_corr(ch, (p[:, None] - p[None, :]) * scs)
    r_kp = _freq_corr(ch, (k[:, None] - p[None, :]) * scs)
    wf = r_kp @ np.linalg.inv(r_pp + pil_var * np.eye(p.size))
    ef = np.clip(1.0 - np.real(np.einsum("kp,kp->k", wf, r_kp.conj())), 0, 1)

    L = scheme.total_symbols
    alld = np.concatenate(scheme.dmrs_symbols())
    win = scheme.window()
    fd, ts = cfg.doppler_hz, cfg.symbol_s
    wt = np.zeros((L, alld.size))
    mse = np.zeros((L, cfg.n_sc))
    e_bar = float(ef.mean())
    for w_id in np.unique(win):
        syms = np.flatnonzero(win == w_id)
        cols = np.flatnonzero(win[alld] == w_id)
        td = alld[cols]
        r_dd = j0(2 * np.pi * fd * ts * (td[:, None] - td[None, :]))
        inv = np.linalg.inv(r_dd + e_bar * np.eye(td.size))
        for l in syms:
            r_l = j0(2 * np.pi * fd * ts * (l - td))
            w = r_l @ inv
            wt[l, cols] = w
            mse[l] = (1.0 - 2 * w @ r_l + w @ r_dd @ w) + ef * (w @ w)
    return _CEFilters(wf, ef, wt, np.clip(mse, 1e-9, 1.0))


def estimate_channel(cfg, scheme, filt: _CEFilters, h, noise, noise_var):
    """Channel estimate on every symbol, (B, L, K, R)."""
    alld = np.concatenate(scheme.dmrs_symbols())
    pil_sd = np.sqrt(noise_var / 10 ** (cfg.dmrs_boost_db / 10))
    ls = h[:, alld, ::2, :] + pil_sd * noise[:, alld, ::2, :]   # (B, D, P, R)
    hf = np.einsum("kp,bdpr->bdkr", filt.wf, ls)
    return np.einsum("ld,bdkr->blkr", filt.wt, hf)


# ----------------------------------------------------------------------------
# data detection
# ----------------------------------------------------------------------------

def _qpsk(bits):
    return ((1 - 2 * bits[..., 0]) + 1j * (1 - 2 * bits[..., 1])) / np.sqrt(2)


L2S_CE_WEIGHTS = (1.0, 1.5, 2.0, 3.0, 4.0, 6.0)


def detect_llrs(cfg: LinkConfig, h, h_est, mse, noise, noise_var, syms, rng,
                snr_out: list | None = None):
    """Code-bit LLRs (positive = 0) of the data on symbols ``syms``.

    ``h``, ``h_est`` (B, L, K, R); ``mse`` (L, K) or None (ideal); returns
    (2 * len(syms) * K, B), bits in order symbol, subcarrier / DFT input,
    (I, Q).  ``snr_out``: append, for each weight kappa of
    ``L2S_CE_WEIGHTS``, the bit SINRs the system simulator's abstraction
    would use (same shape): the ideal per-subcarrier SINR s = |h|^2 / N0,
    degraded by the scaled LMMSE error variance m' = kappa m of the symbol
    to s (1 - m') / (1 + m' s / N_rx), then DFT-s-OFDM's mu / (1 - mu).
    """
    b, _, k, _ = h.shape
    bits = rng.integers(0, 2, size=(b, len(syms), k, 2))   # scrambled bits
    d = _qpsk(bits)
    hs, he = h[:, syms], h_est[:, syms]
    sd = np.sqrt(noise_var)
    nz = noise[:, syms]
    s_eff = noise_var + (0.0 if mse is None else mse[syms][None, :, :])
    if cfg.waveform == "dfts":
        x = np.fft.fft(d, axis=2) / np.sqrt(k)
        y = hs * x[..., None] + sd * nz
        g2 = np.sum(np.abs(he) ** 2, axis=3)
        a = g2 / (g2 + s_eff)
        z = np.sum(he.conj() * y, axis=3) / (g2 + s_eff)
        mu = a.mean(axis=2, keepdims=True)
        dh = np.fft.ifft(z, axis=2) * np.sqrt(k) / mu
        sinr = mu / (1 - mu)
    elif cfg.waveform == "cp":
        y = hs * d[..., None] + sd * nz
        g2 = np.sum(np.abs(he) ** 2, axis=3)
        dh = np.sum(he.conj() * y, axis=3) / g2
        sinr = g2 / s_eff
    else:
        raise ValueError(cfg.waveform)
    l_i = 2 * np.sqrt(2) * sinr * dh.real
    l_q = 2 * np.sqrt(2) * sinr * dh.imag
    llr = np.stack([l_i, l_q], axis=-1) * (1 - 2 * bits)    # descramble
    if snr_out is not None:
        st = np.sum(np.abs(hs) ** 2, axis=3) / noise_var          # (b, n, k)
        m = (np.zeros(len(syms)) if mse is None else mse[syms].mean(axis=1))
        m = m[None, :, None]
        nr = h.shape[3]
        per_w = []
        for kap in L2S_CE_WEIGHTS:
            mm = np.minimum(kap * m, 0.95)
            sd_ = st * (1 - mm) / (1 + mm * st / nr)
            if cfg.waveform == "dfts":
                mu_ = (sd_ / (1 + sd_)).mean(axis=2, keepdims=True)
                sd_ = np.broadcast_to(mu_ / (1 - mu_), sd_.shape)
            per_w.append(np.repeat(sd_[..., None], 2, axis=-1).reshape(b, -1).T)
        snr_out.append(per_w)
    return llr.reshape(b, -1).T


# ----------------------------------------------------------------------------
# BLER simulation
# ----------------------------------------------------------------------------

@dataclass
class BlerCurve:
    scheme: str
    snr_db: np.ndarray
    bler: np.ndarray
    n_tb: np.ndarray
    code_rate: float            # TBS+CRC over all coded bits sent
    dmrs_overhead: float
    zc: int
    extra: dict = field(default_factory=dict)

    def required_snr_db(self, target: float = 0.1) -> float:
        """SNR at BLER = ``target`` by log-linear interpolation (nan if the
        grid does not bracket it)."""
        s, p = self.snr_db, np.clip(self.bler, 1e-5, 1)
        for i in range(len(s) - 1):
            if p[i] >= target > p[i + 1] or (p[i] > target >= p[i + 1]):
                y0, y1 = np.log10(p[i]), np.log10(p[i + 1])
                return float(s[i] + (np.log10(target) - y0) * (s[i + 1] - s[i])
                             / (y1 - y0))
        return float("nan")


def scheme_code(cfg: LinkConfig, scheme: PUSCHScheme):
    """(CodeParams, E of the first transmission, rate-matching index arrays)."""
    n_e = [len(d) * cfg.n_sc * QM for d in scheme.data_symbols()]
    e = n_e[0]
    cp = code_params(cfg.tbs, cfg.tbs / (sum(n_e) if scheme.tboms else e))
    if cp.c != 1:
        raise NotImplementedError("one code block per TB only")
    if scheme.tboms:
        return cp, e, [rate_match_indices(cp, n_e[o], scheme.rv[0], QM, n_prev=sum(n_e[:o]))
                       for o in range(scheme.n_occasions)]
    idx = [rate_match_indices(cp, n_e[o], scheme.rv[o % len(scheme.rv)], QM)
           for o in range(scheme.n_occasions)]
    return cp, e, idx


def _grid(snr_db, si):
    """SNR grid of scheme ``si``: a common grid or one per scheme."""
    if len(snr_db) and np.ndim(snr_db[0]) > 0:
        return list(snr_db[si])
    return list(snr_db)


def simulate_point(cfg: LinkConfig, schemes: Sequence[PUSCHScheme],
                   snr_db, h, ch, noise, rng, pred: list | None = None):
    """Block errors of one channel batch, per scheme a list over its grid.
    ``pred``: per scheme an array to which the BLER predicted by the
    link-to-system abstraction (summed over the batch) is added."""
    b = h.shape[0]
    err = []
    for si, sc in enumerate(schemes):
        grid = _grid(snr_db, si)
        err.append(np.zeros(len(grid), int))
        cp, e, idx = scheme_code(cfg, sc)
        code = lifted_code(cp.bg, cp.zc)
        hh = h[:, :sc.total_symbols]
        nz = noise[:, :sc.total_symbols]
        for qi, snr in enumerate(grid):
            nv = 10 ** (-snr / 10)
            if cfg.ideal_ce:
                he, mse = hh, None
            else:
                filt = ce_filters(cfg, sc, ch, nv)
                he = estimate_channel(cfg, sc, filt, hh, nz, nv)
                mse = filt.mse
            snrs = [] if pred is not None else None
            llrs = [detect_llrs(cfg, hh, he, mse, nz, nv, list(ds), rng, snrs)
                    for ds in sc.data_symbols()]
            if pred is not None:
                for wi in range(len(L2S_CE_WEIGHTS)):
                    pred[si][wi, qi] += predicted_bler(
                        cp, idx, [x[wi] for x in snrs]).sum()
            full = derate_match(cp, llrs, idx)
            ok = decode_bp(code, full, cp.k_prime, cfg.max_iter)
            err[si][qi] = b - int(ok.sum())
    return err


def predicted_bler(cp, idx, snrs) -> np.ndarray:
    """(B,) BLER the MIB abstraction predicts from each realisation's bit
    SINRs ``snrs`` (one (E, B) array per transmission)."""
    from .l2s import bit_mi, cb_bler
    acc = np.zeros((cp.n, snrs[0].shape[1]))
    for i, s in zip(idx, snrs):
        np.add.at(acc, i, s)
    rho = bit_mi(acc).sum(axis=0) / cp.k_prime
    fill = cp.k_prime / sum(i.size for i in idx)
    return np.array([cb_bler(r, cp.k_prime, fill) for r in rho])


def simulate_bler(cfg: LinkConfig, schemes: Sequence[PUSCHScheme],
                  snr_db, n_tb: int, seed: int = 1, batch: int = 200,
                  predict: bool = False) -> list:
    """BLER of each scheme, the same channel and noise realisations for
    every scheme (common random numbers).  ``snr_db`` is one grid for all
    schemes or a list of grids, one per scheme.  ``predict``: also the
    BLER predicted by the link-to-system abstraction, in
    ``extra['l2s_bler']``, one row per weight of ``L2S_CE_WEIGHTS``."""
    rng = np.random.default_rng(seed)
    L = max(s.total_symbols for s in schemes)
    err = [np.zeros(len(_grid(snr_db, i)), int) for i in range(len(schemes))]
    pred = ([np.zeros((len(L2S_CE_WEIGHTS), len(_grid(snr_db, i))))
             for i in range(len(schemes))] if predict else None)
    done = 0
    while done < n_tb:
        bsz = min(batch, n_tb - done)
        h, ch = channel_batch(cfg, L, rng, bsz)
        noise = (rng.standard_normal(h.shape)
                 + 1j * rng.standard_normal(h.shape)) / np.sqrt(2)
        for e, add in zip(err, simulate_point(cfg, schemes, snr_db, h, ch,
                                              noise, rng, pred)):
            e += add
        done += bsz
    out = []
    for si, sc in enumerate(schemes):
        cp, _, idx = scheme_code(cfg, sc)
        grid = _grid(snr_db, si)
        out.append(BlerCurve(sc.name, np.asarray(grid, float), err[si] / done,
                             np.full(len(grid), done),
                             (cfg.tbs + (24 if cfg.tbs > 3824 else 16))
                             / sum(i.size for i in idx),
                             sc.dmrs_overhead, cp.zc,
                             extra=({"l2s_bler": pred[si] / done} if predict else {})))
    return out


def auto_grids(cfg: LinkConfig, schemes, coarse, n_pilot: int = 200,
               hi_bler: float = 0.7, lo_bler: float = 0.01,
               margin_db: float = 1.0, step: float = 0.5,
               seed: int = 99) -> list:
    """Per-scheme SNR grids (step ``step``) from BLER ``hi_bler`` to
    ``margin_db`` past the first point at or below ``lo_bler``, from a short
    pilot run on the ``coarse`` grid."""
    pilot = simulate_bler(cfg, schemes, coarse, n_pilot, seed=seed)
    grids = []
    for c in pilot:
        s, p = c.snr_db, c.bler
        lo = s[p >= hi_bler].max() if (p >= hi_bler).any() else s[0]
        hi = (s[p <= lo_bler].min() if (p <= lo_bler).any() else s[-1]) \
            + margin_db
        lo = np.floor(lo / step) * step
        grids.append(list(np.arange(lo, hi + step / 2, step)))
    return grids


def tbs_for_mcs(n_prb: int, mcs: int, n_data_symbols: int = 12,
                mcs_table: int = 1) -> int:
    """TBS of TS 38.214 6.1.4.2 for one slot (no xOverhead, one layer)."""
    from nrdlsim import mcs_tables, tbs
    m = mcs_tables.get_mcs(mcs, mcs_table)
    return tbs.compute_tbs(12 * n_data_symbols, n_prb, m.modulation_order,
                           m.target_code_rate, 1)


def with_cfg(cfg: LinkConfig, **kw) -> LinkConfig:
    return replace(cfg, **kw)

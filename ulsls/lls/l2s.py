"""Link-to-system abstraction for NR LDPC transmissions over several
occasions: mutual information per coded bit (MIB), calibrated on the
bit-true decoder of :mod:`ulsls.lls.nr_ldpc`.

The model follows the circular buffer exactly.  Every transmission
(repetition, HARQ retransmission, or one slot of a long PUSCH) maps its
coded bits to buffer positions (:func:`nr_ldpc.rate_match_indices`).  The
SNR of a bit is the post-equaliser SINR of the symbol that carries it
(QPSK: the bit LLR mean is 2 SINR, so repeated bits add their SINRs, which
is chase combining).  A buffer bit with accumulated SNR s carries
J(s) bits of mutual information, the BI-AWGN capacity.  The decoding
metric is

    rho = sum over buffer bits of J(s_bit) / K',

the mutual information collected per payload bit.  Under incremental
redundancy every new bit adds information; under chase combining the
same bits get more reliable, with diminishing returns.  rho is mapped to a
code-block error rate with a logistic curve whose 50 % and 10 % points
depend on the code-block size K' and the code rate the buffer was filled
at; both are calibrated with AWGN runs of the bit-true decoder
(:func:`calibrate`, stored in ``data/l2s_calibration.json``).
"""

from __future__ import annotations

import json
import os
from functools import lru_cache

import numpy as np

from . import nr_ldpc as L

_CAL_PATH = os.path.join(os.path.dirname(__file__), "data", "l2s_calibration.json")


# ----------------------------------------------------------------------------
# J function: mutual information of a BPSK bit with LLR mean 2 s
# ----------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _j_table():
    s_db = np.linspace(-30, 25, 1101)
    s = 10 ** (s_db / 10)
    x, w = np.polynomial.hermite_e.hermegauss(80)       # N(0, 1) nodes
    w = w / w.sum()
    mu = 2 * s[:, None]
    llr = mu + np.sqrt(2 * mu) * x[None, :]
    j = 1 - (w[None, :] * np.logaddexp(0, -llr) / np.log(2)).sum(axis=1)
    return s_db, np.clip(j, 0, 1)


def bit_mi(snr_lin) -> np.ndarray:
    """J(s): mutual information of a coded bit at QPSK symbol SINR s."""
    s_db, j = _j_table()
    x = 10 * np.log10(np.maximum(np.asarray(snr_lin, float), 1e-6))
    return np.interp(x, s_db, j)


# ----------------------------------------------------------------------------
# buffer accounting
# ----------------------------------------------------------------------------

class BufferMI:
    """Accumulated bit SNR over the circular buffer of one code block."""

    def __init__(self, cp: L.CodeParams):
        self.cp = cp
        self.snr = np.zeros(cp.n)
        self.e_total = 0

    def add(self, idx: np.ndarray, bit_snr: np.ndarray) -> None:
        """Add one transmission: ``idx`` buffer positions of its bits (in
        transmission order), ``bit_snr`` the SINR of each bit's symbol."""
        np.add.at(self.snr, idx, bit_snr)
        self.e_total += idx.size

    def rho(self) -> float:
        return float(bit_mi(self.snr[self.snr > 0]).sum() / self.cp.k_prime)

    def fill_rate(self) -> float:
        """K' over the coded bits sent so far (the rate at which the
        decoder sees the code)."""
        return self.cp.k_prime / max(self.e_total, 1)


# ----------------------------------------------------------------------------
# calibration
# ----------------------------------------------------------------------------

CAL_TBS = (104, 296, 552, 1064, 1928, 3824)
CAL_RATES = (0.06, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.65)


def _awgn_bler(cp, e, snr_db_grid, n, rng):
    code = L.lifted_code(cp.bg, cp.zc)
    idx = L.rate_match_indices(cp, e, 0, 2)
    out = []
    for snr_db in snr_db_grid:
        s = 10 ** (snr_db / 10)
        # QPSK bit: y = 1/sqrt2 + N(0, 1/(2s)), LLR = 2 sqrt2 s y (mean 2s)
        y = 1 / np.sqrt(2) + rng.standard_normal((e, n)) / np.sqrt(2 * s)
        full = L.derate_match(cp, [2 * np.sqrt(2) * s * y], [idx])
        out.append(1 - L.decode_bp(code, full, cp.k_prime).mean())
        if out[-1] < 0.003 and len(out) > 2:
            break
    return np.array(out)


def calibrate(n: int = 600, seed: int = 7, verbose: bool = False) -> dict:
    """AWGN calibration: for each (TBS, rate), rho at code-block BLER 50 %
    and 10 % (QPSK, contiguous RV 0 transmission of E = K'/R bits)."""
    rng = np.random.default_rng(seed)
    rows = []
    for tbs in CAL_TBS:
        for r in CAL_RATES:
            cp = L.code_params(tbs, r)
            e = int(2 * round(cp.k_prime / r / 2))
            buf = BufferMI(cp)
            idx = L.rate_match_indices(cp, e, 0, 2)

            def rho_at(snr_db):
                buf.snr[:] = 0
                buf.add(idx, np.full(e, 10 ** (snr_db / 10)))
                return buf.rho()

            # coarse search around the capacity point, then a fine grid
            lo = -15.0
            grid = np.arange(lo, 8.0, 0.5)
            rhos = np.array([rho_at(g) for g in grid])
            start = grid[max(np.searchsorted(rhos, 0.9) - 1, 0)]
            fine = np.arange(start, start + 4.0, 0.2)
            bl = _awgn_bler(cp, e, fine, n, rng)
            fr = np.array([rho_at(g) for g in fine[:bl.size]])
            row = dict(tbs=tbs, rate=r, k_prime=cp.k_prime, zc=cp.zc, bg=cp.bg,
                       rho50=_cross(fr, bl, 0.5), rho10=_cross(fr, bl, 0.1),
                       rho01=_cross(fr, bl, 0.01))
            rows.append(row)
            if verbose:
                print(row, flush=True)
    return dict(n=n, rows=rows)


def _cross(x, bler, target):
    lb = np.log10(np.clip(bler, 1e-4, 1))
    t = np.log10(target)
    for i in range(len(x) - 1):
        if lb[i] >= t > lb[i + 1]:
            return float(x[i] + (t - lb[i]) * (x[i + 1] - x[i]) / (lb[i + 1] - lb[i]))
    return float("nan")


@lru_cache(maxsize=None)
def _cal():
    with open(_CAL_PATH) as fh:
        rows = json.load(fh)["rows"]
    k = np.array(sorted({r["k_prime"] for r in rows}), float)
    rate = np.array(sorted({r["rate"] for r in rows}), float)
    r50 = np.full((k.size, rate.size), np.nan)
    r10 = np.full_like(r50, np.nan)
    for r in rows:
        i, j = np.searchsorted(k, r["k_prime"]), np.searchsorted(rate, r["rate"])
        r50[i, j], r10[i, j] = r["rho50"], r["rho10"]
    return np.log(k), rate, r50, r10


def _interp2(lk, rate, tab, x, y):
    x = np.clip(x, lk[0], lk[-1])
    y = np.clip(y, rate[0], rate[-1])
    i = np.clip(np.searchsorted(lk, x) - 1, 0, lk.size - 2)
    j = np.clip(np.searchsorted(rate, y) - 1, 0, rate.size - 2)
    tx = (x - lk[i]) / (lk[i + 1] - lk[i])
    ty = (y - rate[j]) / (rate[j + 1] - rate[j])
    return ((1 - tx) * (1 - ty) * tab[i, j] + tx * (1 - ty) * tab[i + 1, j]
            + (1 - tx) * ty * tab[i, j + 1] + tx * ty * tab[i + 1, j + 1])


def cb_bler(rho: float, k_prime: int, fill_rate: float) -> float:
    """Code-block error rate at collected information ``rho`` per payload
    bit, for a block of K' bits whose buffer was filled at ``fill_rate``."""
    lk, rate, r50, r10 = _cal()
    a = _interp2(lk, rate, r50, np.log(k_prime), fill_rate)
    b = _interp2(lk, rate, r10, np.log(k_prime), fill_rate)
    slope = np.log(9.0) / max(b - a, 1e-3)          # logistic: 10 % at b
    return float(1.0 / (1.0 + np.exp(slope * (rho - a))))


def tb_bler(buffers: list) -> float:
    """TB error rate of independently decoded code blocks."""
    ok = 1.0
    for buf in buffers:
        ok *= 1.0 - cb_bler(buf.rho(), buf.cp.k_prime, buf.fill_rate())
    return 1.0 - ok

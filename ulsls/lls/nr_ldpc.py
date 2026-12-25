"""Bit-true NR LDPC for link-level simulation (TS 38.212 clauses 5.2.2,
5.3.2 and 5.4.2).

* the two NR base graphs (Tables 5.3.2-2/3, shift values per lifting-size
  set, see ``data/README.md``) lifted to the parity-check matrix H of
  lifting size Zc;
* TB CRC + code-block segmentation (clause 5.2.2, via
  :func:`nrdlsim.ldpc.segment_transport_block`), filler bits;
* rate matching (clause 5.4.2): the first 2 Zc systematic bits are never
  sent, the circular buffer of N_cb = N bits (no limited-buffer rate
  matching, the PUSCH default) is read from the RV start k0 of Table
  5.4.2.1-2 skipping filler bits, then bit-interleaved over Qm rows;
* a batched flooding sum-product (belief-propagation) decoder with early
  stopping, on scipy sparse incidence matrices.

The link-level simulator sends the all-zero codeword through a scrambled
modulator (NR's PUSCH scrambling makes the bits on the air random, so the
channel is symmetric and the all-zero codeword is representative); a code
block is in error when any of its K' payload bits decodes to 1, i.e. the
CRC is treated as ideal.  This avoids an encoder; the tests check that the
lifted H matches the base graph and that the decoder corrects noise.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy import sparse

from nrdlsim.ldpc import segment_transport_block

_DATA = os.path.join(os.path.dirname(__file__), "data")

# TS 38.212 Table 5.3.2-1: lifting-size sets i_LS = 0..7 (Z = a * 2^j)
_LS_A = (2, 3, 5, 7, 9, 11, 13, 15)


def lifting_set_index(zc: int) -> int:
    """i_LS of lifting size Zc (Table 5.3.2-1)."""
    for i, a in enumerate(_LS_A):
        z = a
        while z <= 384:
            if z == zc:
                return i
            z *= 2
    raise ValueError(f"{zc} is not an NR lifting size")


@lru_cache(maxsize=None)
def base_graph(bg: int):
    """(rows, cols, V[n_entries, 8]) of base graph ``bg`` (1 or 2)."""
    path = os.path.join(_DATA, f"nr_bg{bg}.csv")
    rows, cols, vals = [], [], []
    r = -1
    with open(path) as fh:
        for ln, line in enumerate(fh):
            if ln < 2:
                continue
            f = line.strip().split(";")
            if f[0] != "":
                r = int(f[0])
            rows.append(r)
            cols.append(int(f[1]))
            vals.append([int(x) for x in f[2:10]])
    return np.array(rows), np.array(cols), np.array(vals)


def bg_dims(bg: int):
    """(rows, columns, systematic columns) of the base graph."""
    return (46, 68, 22) if bg == 1 else (42, 52, 10)


@dataclass(frozen=True)
class LiftedCode:
    """Parity-check matrix of one (bg, Zc) as edge lists and incidence."""

    bg: int
    zc: int
    n: int                     # codeword length (68 or 52) * Zc
    n_chk: int
    edge_var: np.ndarray       # (E,) variable node of each edge
    edge_chk: np.ndarray       # (E,) check node of each edge
    chk_inc: sparse.csr_matrix  # (n_chk, E): check <- edge
    var_inc: sparse.csr_matrix  # (n, E): variable <- edge
    h: sparse.csr_matrix       # (n_chk, n) parity-check matrix


@lru_cache(maxsize=None)
def lifted_code(bg: int, zc: int) -> LiftedCode:
    """Lift base graph ``bg`` with Zc: block (i, j) is the Zc x Zc identity
    cyclically shifted right by P = V_ij mod Zc (clause 5.3.2), i.e. check
    row i*Zc + t connects to variable j*Zc + (t + P) mod Zc."""
    rows, cols, vals = base_graph(bg)
    ils = lifting_set_index(zc)
    shift = vals[:, ils] % zc
    m, nb, _ = bg_dims(bg)
    t = np.arange(zc)
    chk = (rows[:, None] * zc + t[None, :]).ravel()
    var = (cols[:, None] * zc + (t[None, :] + shift[:, None]) % zc).ravel()
    e = chk.size
    n, n_chk = nb * zc, m * zc
    ones = np.ones(e)
    chk_inc = sparse.csr_matrix((ones, (chk, np.arange(e))), shape=(n_chk, e))
    var_inc = sparse.csr_matrix((ones, (var, np.arange(e))), shape=(n, e))
    h = sparse.csr_matrix((ones, (chk, var)), shape=(n_chk, n))
    return LiftedCode(bg, zc, n, n_chk, var, chk, chk_inc, var_inc, h)


# ----------------------------------------------------------------------------
# segmentation and rate matching
# ----------------------------------------------------------------------------

@dataclass(frozen=True)
class CodeParams:
    """LDPC parameters of one transport block (clause 5.2.2)."""

    tbs: int
    bg: int
    c: int            # code blocks
    k_prime: int      # payload bits per CB (incl. CRCs)
    k: int            # 22 Zc or 10 Zc
    zc: int

    @property
    def n(self) -> int:
        """Circular-buffer length N = 66 Zc (BG1) or 50 Zc (BG2)."""
        return (66 if self.bg == 1 else 50) * self.zc

    @property
    def n_filler(self) -> int:
        return self.k - self.k_prime


def code_params(tbs: int, code_rate: float) -> CodeParams:
    """Base graph and segmentation of a ``tbs``-bit TB at rate ``code_rate``."""
    s = segment_transport_block(int(tbs), float(code_rate))
    return CodeParams(int(tbs), s.bg, s.c, s.k_prime, s.k, s.zc)


def rv_start(cp: CodeParams, rv: int) -> int:
    """k0 of Table 5.4.2.1-2 with N_cb = N."""
    ncb, zc = cp.n, cp.zc
    if cp.bg == 1:
        num, den = (0, 17, 33, 56)[rv], 66
    else:
        num, den = (0, 13, 25, 43)[rv], 50
    return (num * ncb // (den * zc)) * zc


def rate_match_indices(cp: CodeParams, e: int, rv: int, qm: int,
                       n_prev: int = 0) -> np.ndarray:
    """Positions in the circular buffer d (length N) of the E transmitted
    bits, in transmission order (after the Qm-row bit interleaver).

    Bit selection reads d from k0 cyclically, skipping filler bits (clause
    5.4.2.1); the interleaver writes the E bits row by row into Qm rows of
    E/Qm and reads them column by column (5.4.2.2).

    ``n_prev``: coded bits the earlier slots of a TB over multiple slots
    (TBoMS) have already read.  Clause 6.2.5 (Rel-17) rate matches a TBoMS
    slot by slot: k0 of Table 5.4.2.1-2 holds for the first slot, and each
    later slot starts at (k0' + H + tau) mod N_cb, i.e. right after the last
    bit of the previous slot (H bits, tau skipped fillers).  Only the
    interleaver restarts in every slot.
    """
    if e % qm:
        raise ValueError("E must be a multiple of Qm")
    ncb = cp.n
    k0 = rv_start(cp, rv)
    fill_lo = cp.k_prime - 2 * cp.zc
    fill_hi = cp.k - 2 * cp.zc
    valid = np.ones(ncb, bool)
    valid[fill_lo:fill_hi] = False
    order = (k0 + np.arange(ncb)) % ncb
    order = order[valid[order]]                 # one pass without filler
    order = np.roll(order, -(n_prev % order.size))
    reps = math.ceil(e / order.size)
    sel = np.tile(order, reps)[:e]
    # interleaver: f[i + j*Qm] = e[i*E/Qm + j]
    return sel.reshape(qm, e // qm).T.reshape(-1)


def derate_match(cp: CodeParams, llr_tx: list, idx: list) -> np.ndarray:
    """Combine received LLRs (each (E_i, B)) of all transmissions of one
    code block into full-codeword LLRs (n_cw, B): repeated bits add
    (chase / incremental-redundancy combining), the 2 Zc punctured
    systematic bits are erasures and filler bits are known zeros."""
    b = llr_tx[0].shape[1]
    d = np.zeros((cp.n, b))
    for l, i in zip(llr_tx, idx):
        np.add.at(d, i, l)
    nb = 68 if cp.bg == 1 else 52
    full = np.zeros((nb * cp.zc, b))
    full[2 * cp.zc:] = d
    full[cp.k_prime:cp.k] = 1e3               # filler bits: known 0
    return full


# ----------------------------------------------------------------------------
# decoders
# ----------------------------------------------------------------------------
#
# ``decode_bp`` is a layered (row-serial) sum-product decoder compiled with
# numba when it is installed (the ``lls`` extra), parallel over the batch;
# without numba it falls back to the flooding numpy decoder
# ``decode_bp_numpy`` (same algorithm family, ~2x the iterations, much
# slower).  Both use the exact check-node rule
# R = sign * phi(sum phi(|t|)), phi(x) = -ln tanh(x/2).

try:                                    # pragma: no cover - optional
    import numba as _nb
except ImportError:                     # pragma: no cover
    _nb = None


def _phi_scalar(x):
    if x < 1e-10:
        x = 1e-10
    elif x > 40.0:
        x = 40.0
    if x >= _PHI_LO:
        # piecewise-linear table, |error| < 1e-4 over [0.25, 32]
        if x >= _PHI_HI:
            return 0.0 if x > 40.0 else -np.log(np.tanh(0.5 * x))
        u = (x - _PHI_LO) * _PHI_SCALE
        i = int(u)
        f = u - i
        return _PHI_TAB[i] * (1.0 - f) + _PHI_TAB[i + 1] * f
    return -np.log(np.tanh(0.5 * x))


_PHI_LO, _PHI_HI, _PHI_SCALE = 0.25, 32.0, 1024.0
_PHI_TAB = -np.log(np.tanh(0.5 * (_PHI_LO + np.arange(
    int((_PHI_HI - _PHI_LO) * _PHI_SCALE) + 2) / _PHI_SCALE)))


def _layered_kernel(llr, k_prime, chk_ptr, chk_var, max_iter, out_ok, out_it):
    n, b = llr.shape
    n_chk = chk_ptr.size - 1
    n_edge = chk_var.size
    for col in _prange(b):
        lv = llr[:, col].copy()
        r = np.zeros(n_edge)
        t = np.zeros(64)
        ph = np.zeros(64)
        it_done = max_iter
        for it in range(max_iter):
            for c in range(n_chk):
                a, z = chk_ptr[c], chk_ptr[c + 1]
                s = 0.0
                par = 0
                for e in range(a, z):
                    x = lv[chk_var[e]] - r[e]
                    t[e - a] = x
                    p = _phi(abs(x))
                    ph[e - a] = p
                    s += p
                    if x < 0:
                        par ^= 1
                for e in range(a, z):
                    x = t[e - a]
                    v = _phi(s - ph[e - a])
                    if par ^ (1 if x < 0 else 0):
                        v = -v
                    r[e] = v
                    lv[chk_var[e]] = x + v
            # syndrome of the hard decision
            good = True
            for c in range(n_chk):
                p = 0
                for e in range(chk_ptr[c], chk_ptr[c + 1]):
                    if lv[chk_var[e]] < 0:
                        p ^= 1
                if p:
                    good = False
                    break
            if good:
                it_done = it + 1
                break
        ok = True
        for i in range(k_prime):
            if lv[i] < 0:
                ok = False
                break
        out_ok[col] = ok
        out_it[col] = it_done


if _nb is not None:
    _prange = _nb.prange
    _phi = _nb.njit(cache=True, inline="always")(_phi_scalar)
    _layered = _nb.njit(parallel=True, cache=True)(_layered_kernel)
else:                                   # pragma: no cover
    _prange = range
    _phi = _phi_scalar
    _layered = None


@lru_cache(maxsize=None)
def _check_csr(bg: int, zc: int):
    code = lifted_code(bg, zc)
    order = np.lexsort((code.edge_var, code.edge_chk))
    chk = code.edge_chk[order]
    ptr = np.searchsorted(chk, np.arange(code.n_chk + 1)).astype(np.int64)
    return ptr, code.edge_var[order].astype(np.int64)


def decode_bp(code: LiftedCode, llr: np.ndarray, k_prime: int,
              max_iter: int = 25, return_iters: bool = False):
    """Decode a batch of all-zero codewords; ``llr`` (n, B), positive = 0.

    Returns a (B,) bool array, True when the K' payload bits decode to 0.
    Layered sum-product with ``max_iter`` iterations (numba), else the
    flooding numpy decoder with twice the iterations.
    """
    llr = np.ascontiguousarray(llr, float)
    if _layered is None:                # pragma: no cover
        return decode_bp_numpy(code, llr, k_prime, 2 * max_iter)
    ptr, var = _check_csr(code.bg, code.zc)
    b = llr.shape[1]
    ok = np.zeros(b, np.bool_)
    its = np.zeros(b, np.int64)
    _layered(llr, int(k_prime), ptr, var, int(max_iter), ok, its)
    return (ok, its) if return_iters else ok


def _phi_np(x):
    x = np.clip(x, 1e-10, 40.0)
    return -np.log(np.tanh(0.5 * x))


def decode_bp_numpy(code: LiftedCode, llr: np.ndarray, k_prime: int,
                    max_iter: int = 40) -> np.ndarray:
    """Flooding sum-product decoding of a batch of all-zero codewords.

    ``llr`` (n, B), positive = bit 0.  Returns a (B,) bool array: True when
    the K' payload bits decode to 0 (block correct).  Columns that satisfy
    every parity check stop early.
    """
    llr = np.asarray(llr, float)
    b = llr.shape[1]
    ok = np.zeros(b, bool)
    active = np.arange(b)
    ev, ec = code.edge_var, code.edge_chk
    ci, vi = code.chk_inc, code.var_inc
    lch = llr
    v2c = lch[ev]                                  # (E, B)
    for _ in range(max_iter):
        mag = _phi_np(np.abs(v2c))
        neg = (v2c < 0).astype(float)
        s = ci @ mag                                # (n_chk, B)
        par = ci @ neg
        ext = _phi_np(s[ec] - mag)
        sign = 1.0 - 2.0 * ((par[ec] - neg) % 2)
        c2v = sign * ext
        tot = lch + vi @ c2v                       # (n, B)
        hard = tot < 0
        synd = (code.h @ hard.astype(float)) % 2
        done = ~synd.any(axis=0)
        if done.any():
            ok[active[done]] = ~hard[:k_prime, done].any(axis=0)
            keep = ~done
            active, lch, tot, c2v = (active[keep], lch[:, keep], tot[:, keep],
                                     c2v[:, keep])
            if active.size == 0:
                return ok
        v2c = tot[ev] - c2v
    ok[active] = ~(tot[:k_prime] < 0).any(axis=0)
    return ok

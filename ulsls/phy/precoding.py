"""PUSCH precoder and rank selection at the gNB from the SRS channel.

Codebook-based PUSCH (TS 38.214 6.1.1.1): the gNB measures the UE's channel
on the SRS ports, picks the transmit rank (TRI) and the wideband TPMI that
maximise the sum over the band of

    log2 det(I + rho W^H H_f^H H_f W),   rho = PSD per RE,

among the TPMIs of the UE's coherence subset, and signals them in the
uplink grant (DCI 0_1).  H is the SRS estimate whitened with the cell's
time-averaged interference-plus-noise covariance (the caller's job): the
gNB cannot know which UEs other cells will schedule, only their average.

``mode='noncodebook'`` (TS 38.214 6.1.1.2): the UE derives up to four
precoders from its own (CSI-RS) view of the channel -- the right singular
vectors of the band-averaged H^H H, without knowledge of the gNB's
interference -- and sends one precoded SRS resource per precoder; the gNB
picks the SRI subset (the layers) with the largest capacity on its
interference-whitened estimate, and the UE transmits those layers with
equal power (||W||_F = 1).

``mode='svd'``: the ideal reciprocity reference, W = the r strongest right
singular vectors of the band-averaged H^H H, each layer with 1/r of the
power (||W||_F = 1).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .codebook_ul import stacked


@dataclass
class ULPrecoder:
    rank: int
    tpmi: int               # -1 for SVD
    w: np.ndarray           # (n_tx, rank)
    capacity: float         # band-summed metric [bit/s/Hz x points]


def _logdet(a: np.ndarray) -> np.ndarray:
    sign, ld = np.linalg.slogdet(a)
    return ld / np.log(2)


def gram(h: np.ndarray) -> np.ndarray:
    """H^H H per frequency point: h (F, n_rx, n_tx) -> (F, n_tx, n_tx)."""
    return np.conj(np.swapaxes(h, -1, -2)) @ h


def select_precoder(g: np.ndarray, rho: float, max_rank: int,
                    mode: str = "codebook", coherence: str = "full",
                    full_power: bool = False) -> ULPrecoder:
    """Best (rank, TPMI) for the Gram matrices ``g`` (F, n_tx, n_tx) of one
    UE at SNR-per-RE ``rho`` (its PSD over noise plus interference)."""
    n_tx = g.shape[-1]
    max_rank = min(max_rank, n_tx)
    best = None
    if mode == "codebook":
        for r in range(1, max_rank + 1):
            w, idx = stacked(n_tx, r, coherence, full_power)        # (N, n_tx, r)
            a = np.einsum("nti,ftu,nuj->nfij", np.conj(w), g, w)    # (N, F, r, r)
            cap = _logdet(np.eye(r) + rho * a).sum(axis=1)          # (N,)
            k = int(np.argmax(cap))
            if best is None or cap[k] > best.capacity + 1e-9:
                best = ULPrecoder(r, int(idx[k]), w[k], float(cap[k]))
    elif mode == "noncodebook":
        raise ValueError("use select_noncodebook for non-codebook PUSCH")
    elif mode == "svd":
        _, v = np.linalg.eigh(g.mean(axis=0))
        v = v[:, ::-1]
        for r in range(1, max_rank + 1):
            w = v[:, :r] / np.sqrt(r)
            a = np.conj(w.T) @ g @ w
            cap = float(_logdet(np.eye(r) + rho * a).sum())
            if best is None or cap > best.capacity + 1e-9:
                best = ULPrecoder(r, -1, w, cap)
    else:
        raise ValueError("mode must be 'codebook' or 'svd'")
    return best


def sinr_from_gram(g: np.ndarray, w: np.ndarray, rho: float) -> np.ndarray:
    """Per-layer MMSE SINR (F, r) of precoder w (n_tx, r) from the Gram
    matrices g (F, n_tx, n_tx) of the whitened channel at power rho per RE:
    1 / [(I + rho W^H G W)^-1]_ll - 1 (the Gram matrix may be a
    bias-corrected estimate, so no channel matrix is needed)."""
    r = w.shape[-1]
    a = np.eye(r) + rho * (np.conj(w.T) @ g @ w)
    d = np.real(np.diagonal(np.linalg.inv(a), axis1=-2, axis2=-1))
    return np.maximum(1.0 / np.maximum(d, 1e-12) - 1.0, 1e-9)


def ue_precoders(g_ue: np.ndarray, n_res: int) -> np.ndarray:
    """The UE's non-codebook candidate precoders (n_tx, n_res): the
    strongest right singular vectors of its band-averaged H^H H."""
    _, v = np.linalg.eigh(g_ue.mean(axis=0))
    return v[:, ::-1][:, :n_res]


def select_noncodebook(g: np.ndarray, v: np.ndarray, rho: float,
                       max_rank: int) -> ULPrecoder:
    """SRI selection: the subset of the UE's precoders ``v`` (n_tx, n_res)
    with the largest band capacity on the gNB's Gram matrices ``g``.  The
    index of the subset (in itertools.combinations order over ranks) is
    returned as ``tpmi``."""
    from itertools import combinations
    best, i = None, 0
    for r in range(1, min(max_rank, v.shape[1]) + 1):
        for sub in combinations(range(v.shape[1]), r):
            w = v[:, list(sub)] / np.sqrt(r)
            a = np.conj(w.T) @ g @ w
            cap = float(_logdet(np.eye(r) + rho * a).sum())
            if best is None or cap > best.capacity + 1e-9:
                best = ULPrecoder(r, i, w, cap)
            i += 1
    return best

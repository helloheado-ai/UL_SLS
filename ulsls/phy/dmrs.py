"""DM-RS based receiver knowledge: channel and covariance estimation error.

The slot loop's gNB receiver can work on estimates instead of the true
effective channel.  Everything is in the domain whitened by the true
other-cell interference-plus-noise covariance R = L L^H, where the effective
channel of one layer is g (n_rx,) and the DM-RS noise is white.

**Pilot energy.**  With type-1 DM-RS and both CDM groups without data (12 REs
per DM-RS symbol and RB, what ``dmrs_re_per_rb`` charges), a port occupies 6
REs per symbol and RB at +3 dB over the data (TS 38.214 Table 6.2.2-1), so
its pilot energy per RB equals ``dmrs_re_per_rb`` data REs.  This holds for up
to 4 ports on single-symbol DM-RS and 8 ports on double-symbol DM-RS with the
same overhead.  Averaged coherently over ``avg_rb`` RBs, the least-squares
estimate of g has the error e ~ CN(0, I / N), N = dmrs_re_per_rb x avg_rb.

**Estimator.**  ghat = a (g + e) with the scalar LMMSE weight a = q / (q +
1/N), q the layer's mean power per antenna; the remaining error has the
variance c = a / N per antenna.  The combiner treats the error of every
co-channel layer as extra noise, (1 + sum_l c_l) I:

    w_l = (Ghat Ghat^H + (1 + sum c) I)^-1 ghat_l.

**SINR.**  The combiner built from the estimates meets the true channels, so
its symbol error is

    MSE_l = |1 - w_l^H g_l|^2 + sum_{l' != l} |w_l^H g_l'|^2 + |w_l|^2

and SINR_l = 1 / MSE_l - 1.  With perfect estimates this is the MMSE-IRC SINR;
otherwise -log2(MSE_l) is still an achievable rate for Gaussian symbols,
whatever the statistics of the channel and of the error.

**Covariance.**  Optionally the combiner uses a sample covariance of the DM-RS
residuals of one RBG instead of R: Rhat = (1 - rho) S + rho tr(R)/n I, with S
Wishart distributed around R.
"""

from __future__ import annotations

import numpy as np


def _h(a: np.ndarray) -> np.ndarray:
    return np.conj(np.swapaxes(a, -1, -2))


def complex_normal(rng, shape) -> np.ndarray:
    """CN(0, 1) samples."""
    return (rng.standard_normal(shape) + 1j * rng.standard_normal(shape)) / np.sqrt(2)


def lmmse_estimate(gw: np.ndarray, n_avg: float, rng):
    """Estimate of the whitened effective channel ``gw`` (F, n_rx, r) from
    pilots worth ``n_avg`` REs per layer.  Returns (ghat, error variance per
    antenna summed over the layers)."""
    q = np.mean(np.abs(gw) ** 2, axis=(0, 1))                 # (r,) mean power
    a = q / (q + 1.0 / n_avg)
    ghat = a * (gw + complex_normal(rng, gw.shape) / np.sqrt(n_avg))
    return ghat, float(np.sum(a) / n_avg)


def sample_covariance(linv: np.ndarray, r_cov: np.ndarray, rbg_f: np.ndarray,
                      n_samples: np.ndarray, loading: float, rng) -> np.ndarray:
    """Whitened estimate L^-1 Rhat L^-H of the covariance, per frequency point.

    ``linv``, ``r_cov``: (F, n, n) of one cell; ``rbg_f`` (F,) the RBG of each
    point; ``n_samples`` (n_rbg,) the DM-RS residual samples of each RBG.  The
    points of an RBG share the sample noise.  ``loading``: rho."""
    n = r_cov.shape[-1]
    out = np.empty_like(r_cov)
    for b in np.unique(rbg_f):
        k = max(int(n_samples[b]), 1)
        x = complex_normal(rng, (n, k))
        s = (1.0 - loading) * (x @ _h(x)) / k
        for f in np.flatnonzero(rbg_f == b):
            lvl = loading * np.real(np.trace(r_cov[f])) / n
            out[f] = s + lvl * (linv[f] @ _h(linv[f]))
    return out


def estimated_sinr(g, ghat, noise_var, others=None, others_hat=None, r_hat_w=None):
    """Per-layer SINR (F, r) after the combiner built from the estimates.

    ``g``, ``ghat`` (F, n, r): the UE's true and estimated whitened channels;
    ``others``, ``others_hat`` (F, n, m): the same of the co-scheduled layers;
    ``noise_var`` (F,): 1 + the summed error variance; ``r_hat_w`` (F, n, n): the
    whitened covariance estimate, None: exact (the identity)."""
    n, r = g.shape[-2:]
    if others is not None:
        g_all = np.concatenate([g, others], axis=-1)
        h_all = np.concatenate([ghat, others_hat], axis=-1)
    else:
        g_all, h_all = g, ghat
    r_w = np.eye(n) if r_hat_w is None else r_hat_w
    a = h_all @ _h(h_all) + np.asarray(noise_var)[:, None, None] * r_w
    w = np.linalg.solve(a, ghat)                              # (F, n, r)
    x = _h(w) @ g_all                                         # (F, r, r + m)
    x[:, np.arange(r), np.arange(r)] -= 1.0
    mse = np.sum(np.abs(x) ** 2, axis=-1) + np.sum(np.abs(w) ** 2, axis=1)
    return np.maximum(1.0 / mse - 1.0, 1e-9)

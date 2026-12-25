"""What the gNB keeps of each UE's SRS between occasions.

**Hopping** (TS 38.211 clause 6.4.1.4.3).  With ``srs_hop_rb`` a UE sounds
that many RBs per symbol instead of its whole band, so a power-limited UE has
n_rb / srs_hop_rb times the power per RE.  Every ``srs_repetition`` symbols it
moves to the next part of the band.  The other parts keep the estimate, and the
noise, of their last visit; the channel moves on meanwhile.  Bands of 4 RBs are
the smallest of the bandwidth table (e.g. C_SRS = 13: 48, 24, 12, 4 RBs).  The
parts are visited in a spread order that starts at a different part for every UE
of a cell; the exact order of the specification is not reproduced, and the last
part is cut at the band edge.

**Level.**  The mean received power of a UE changes slowly, so the gNB averages
it over the band and over occasions, after taking off the known noise power.  An
average that is not above its own standard deviation says no more than "at most
that", and is replaced by it.

**Weighting.**  With the level q as prior variance of every channel
coefficient, an LS estimate h + e, e ~ CN(0, var), leaves

    mean  a (h + e),  a = q / (q + var),     variance  a var,

so the mean of |h|^2 is |a (h + e)|^2 + a var: unbiased over UEs of level q,
never negative, and close to q itself where the SRS says nothing.
"""

from __future__ import annotations

import numpy as np


def hop_order(n: int) -> np.ndarray:
    """A spread visiting order of ``n`` parts: steps of about 0.4 n."""
    step = max(int(round(0.4 * n)), 1)
    while np.gcd(step, n) != 1:
        step += 1
    return np.arange(n) * step % n


class SRSTracker:
    def __init__(self, n_ue, first_rb, n_rb, fb, repetition, serving):
        self.forget = fb.srs_level_forget
        hop = fb.srs_hop_rb or n_rb
        self.part = first_rb // hop                            # (F,) part of each point
        self.order = hop_order(int(self.part.max()) + 1)
        self.hops = fb.srs_symbols // repetition if fb.srs_hop_rb else 1
        # position of a UE among the UEs of its cell
        self.start = np.array([np.sum(serving[:u] == serving[u]) for u in range(n_ue)])
        self.h = [None] * n_ue
        self.var = np.full((n_ue, len(first_rb)), np.inf)
        self.level = np.zeros(n_ue)
        self.level_var = np.zeros(n_ue)
        self.count = np.zeros(n_ue, int)

    def sounded(self, u: int, occasion: int) -> np.ndarray:
        """(F,) the points UE ``u`` sounds in an occasion."""
        i = self.start[u] + occasion * self.hops + np.arange(self.hops)
        return np.isin(self.part, self.order[i % len(self.order)])

    def update(self, u: int, occasion: int, h_ls, var):
        """Store the estimate of this occasion; returns the estimate (F, n_s,
        n_u) and noise variance (F,) of every point, infinite if never sounded."""
        on = self.sounded(u, occasion)
        if self.h[u] is None:
            self.h[u] = np.zeros_like(h_ls)
        self.h[u][on], self.var[u, on] = h_ls[on], var[on]
        # mean received power, and the variance of that mean due to the noise
        p = np.mean(np.abs(h_ls[on]) ** 2) - np.mean(var[on])
        p_var = np.mean(var[on] ** 2) / h_ls[on].size
        self.count[u] += 1
        w = max(self.forget, 1.0 / self.count[u])
        self.level[u] += w * (p - self.level[u])
        self.level_var[u] = (1 - w) ** 2 * self.level_var[u] + w ** 2 * p_var
        return self.h[u].copy(), self.var[u].copy()

    def shrink(self, u: int, h_ls, var):
        """LMMSE weighting: (estimate, remaining variance per coefficient)."""
        q = max(self.level[u], np.sqrt(self.level_var[u]))
        a = q / (q + var)                                      # 0 if never sounded
        return a[:, None, None] * h_ls, q * (1.0 - a)

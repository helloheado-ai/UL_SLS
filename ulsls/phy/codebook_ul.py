"""NR uplink codebooks for codebook-based PUSCH, TS 38.211 clause 6.3.1.5.

Precoding matrices W (ports x layers) for CP-OFDM (transform precoding
disabled), indexed by TPMI:

  2 ports: Table 6.3.1.5-1 (1 layer, TPMI 0-5), Table 6.3.1.5-4 (2 layers,
           TPMI 0-2);
  4 ports: Table 6.3.1.5-3 (1 layer, TPMI 0-27), Table 6.3.1.5-5 (2 layers,
           TPMI 0-21), Table 6.3.1.5-6 (3 layers, TPMI 0-6), Table 6.3.1.5-7
           (4 layers, TPMI 0-4).

The tables are generated from their closed-form structure (selection,
co-phasing of the port pairs {0, 2} / {1, 3}, and the 4-port DFT-like
vectors [1, x, y, xy]) with the scaling of the specification, so that
||W||_F^2 is the fraction of P_PUSCH a Rel-15 UE transmits (TS 38.213
7.1.1: the power is scaled by the ratio of non-zero ports to the configured
ports): 1/4 for a non-coherent 4-port rank-1 TPMI, 1/2 for a partially
coherent one, 1 for a fully coherent one.  ``full_power=True`` normalises
every TPMI to ||W||_F = 1 (the Rel-16 ``fullpower`` mode).

Each TPMI carries its coherence class: 'non' (each layer on one port),
'partial' (each layer on one co-phased port pair) or 'full'.  The
``codebookSubset`` of TS 38.214 6.1.1.1 limits a UE to the TPMIs at or below
its coherence capability: 'nonCoherent' < 'partialAndNonCoherent' <
'fullyAndPartialAndNonCoherent'.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

QPSK = (1, 1j, -1, -1j)
COPHASE = (1, -1, 1j, -1j)        # co-phasing order of the 2-port / pair TPMIs
COHERENCE = ("non", "partial", "full")


@dataclass(frozen=True)
class TPMI:
    rank: int
    index: int
    coherence: str           # 'non' | 'partial' | 'full'
    w: np.ndarray            # (ports, rank), spec scaling


def _cols(*cols):
    return np.array(cols, complex).T


def _two_port():
    s = 1 / np.sqrt(2)
    r1 = [(_cols([1, 0]) * s, "non"), (_cols([0, 1]) * s, "non")]
    r1 += [(_cols([1, q]) * s, "full") for q in COPHASE]
    r2 = [(np.eye(2, dtype=complex) * s, "non"),
          (np.array([[1, 1], [1, -1]], complex) / 2, "full"),
          (np.array([[1, 1], [1j, -1j]], complex) / 2, "full")]
    return {1: r1, 2: r2}


def _four_port():
    e = np.eye(4, dtype=complex)
    # --- rank 1 (Table 6.3.1.5-3) ---
    r1 = [(e[:, [p]] / 2, "non") for p in range(4)]
    for first in (0, 1):                              # pair {0,2}, then {1,3}
        for q in COPHASE:
            v = np.zeros(4, complex)
            v[first], v[first + 2] = 1, q
            r1.append((v[:, None] / 2, "partial"))
    for x in QPSK:
        for y in QPSK:
            r1.append((np.array([1, x, y, x * y], complex)[:, None] / 2, "full"))
    # --- rank 2 (Table 6.3.1.5-5) ---
    pairs = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
    r2 = [(e[:, list(p)] / 2, "non") for p in pairs]
    for a, b in [(1, -1j), (1, 1j), (-1j, 1), (-1j, -1),
                 (-1, -1j), (-1, 1j), (1j, 1), (1j, -1)]:
        r2.append((_cols([1, 0, a, 0], [0, 1, 0, b]) / 2, "partial"))
    for x in QPSK:
        for y in (1, 1j):
            w = _cols([1, x, y, x * y], [1, x, -y, -x * y])
            r2.append((w / (2 * np.sqrt(2)), "full"))
    # --- rank 3 (Table 6.3.1.5-6) ---
    r3 = [(e[:, :3] / 2, "non"),
          (_cols([1, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]) / 2, "partial"),
          (_cols([1, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]) / 2, "partial")]
    for x in (1, -1):
        for y in (1, 1j):
            w = _cols([1, x, y, x * y], [1, -x, y, -x * y], [1, x, -y, -x * y])
            r3.append((w / (2 * np.sqrt(3)), "full"))
    # --- rank 4 (Table 6.3.1.5-7) ---
    r4 = [(e / 2, "non")]
    for y in (1, 1j):
        w = _cols([1, 0, y, 0], [1, 0, -y, 0], [0, 1, 0, y], [0, 1, 0, -y])
        r4.append((w / (2 * np.sqrt(2)), "partial"))
    for y in (1, 1j):
        w = _cols([1, 1, y, y], [1, -1, y, -y], [1, 1, -y, -y], [1, -1, -y, y])
        r4.append((w / 4, "full"))
    return {1: r1, 2: r2, 3: r3, 4: r4}


@lru_cache(maxsize=None)
def codebook(n_ports: int, rank: int) -> tuple:
    """All TPMIs of ``rank`` layers on ``n_ports`` ports (spec order)."""
    if n_ports == 1:
        if rank != 1:
            raise ValueError("one port supports rank 1 only")
        return (TPMI(1, 0, "full", np.ones((1, 1), complex)),)
    tables = {2: _two_port, 4: _four_port}
    if n_ports not in tables:
        raise ValueError("UL codebooks exist for 1, 2 and 4 ports")
    t = tables[n_ports]()
    if rank not in t:
        raise ValueError(f"rank {rank} not supported with {n_ports} ports")
    return tuple(TPMI(rank, i, c, w) for i, (w, c) in enumerate(t[rank]))


SUBSETS = {"non": ("non",), "partial": ("non", "partial"),
           "full": ("non", "partial", "full")}


def allowed(n_ports: int, rank: int, coherence: str = "full",
            full_power: bool = False) -> list:
    """TPMIs a UE of the given coherence capability may use; with
    ``full_power`` each scaled to ||W||_F = 1."""
    if coherence not in SUBSETS:
        raise ValueError(f"coherence must be one of {tuple(SUBSETS)}")
    out = [t for t in codebook(n_ports, rank) if t.coherence in SUBSETS[coherence]]
    if full_power:
        out = [TPMI(t.rank, t.index, t.coherence, t.w / np.linalg.norm(t.w))
               for t in out]
    return out


def stacked(n_ports: int, rank: int, coherence: str = "full",
            full_power: bool = False):
    """(W (n, ports, rank), TPMI indices) of :func:`allowed`."""
    ts = allowed(n_ports, rank, coherence, full_power)
    return np.stack([t.w for t in ts]), np.array([t.index for t in ts])

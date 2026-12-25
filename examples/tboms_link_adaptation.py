"""Why the two-slot schemes differ at the cell edge: MCS choice and expected
throughput with HARQ at a fixed SINR, from the coverage-mode link model.

    python examples/tboms_link_adaptation.py --rb 4

For each post-IRC SINR the link adaptation of ``ulsls.engine.coverage``
picks the MCS (10 % BLER target, table 3), and up to four HARQ transmissions
are followed with the engine's rule (an independent draw at the BLER of the
accumulated buffer).  Flat, constant channel; no OLLA.
"""

from __future__ import annotations

import argparse

import numpy as np

from ulsls.engine.coverage import CoverageLink

SCHEMES = ("Rep x2, pos1", "Rep x2, pos1, bundled", "TBoMS x2, pos1",
           "TBoMS x2, pos1, bundled", "Long 28, 4 DM-RS")


def expected(link: CoverageLink, sinr_db: float, m_rb: int, speed_kmh=3.0, max_tx=4):
    """(MCS, TBS, first-transmission BLER, delivered bits per slot)."""
    s = 10 ** (sinr_db / 10)
    mcs = link.select_mcs(s, m_rb, speed_kmh)
    tb = link.new_tb(mcs, m_rb)
    alive, sent, first = 1.0, 0.0, None
    for _ in range(max_tx):
        sent += alive
        for _ in range(link.n_slots):
            link.add_part(tb, np.array([s]), np.ones(1), speed_kmh)
        p = link.finish(tb)
        first = p if first is None else first
        alive *= p
    return mcs, tb["bits"], first, tb["bits"] * (1 - alive) / (sent * link.n_slots)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rb", type=int, default=4)
    ap.add_argument("--sinr", default="-18,-16,-14,-12,-10,-8,-6,-4")
    a = ap.parse_args()
    print("| SINR | " + " | ".join(SCHEMES) + " |")
    print("| --- |" + " --- |" * len(SCHEMES))
    links = [CoverageLink(n, 4, 30e3, 3.5e9) for n in SCHEMES]
    for x in (float(v) for v in a.sinr.split(",")):
        cells = []
        for link in links:
            mcs, bits, p, t = expected(link, x, a.rb)
            cells.append(f"{t:.1f} (MCS {mcs}, {bits} bits, BLER {p:.2f})")
        print(f"| {x:.0f} dB | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()

"""PUSCH transmit power, TS 38.213 clause 7.1.1.

For a PUSCH transmission on an active UL BWP with M_RB resource blocks at
numerology mu, without Delta_TF:

    P_PUSCH = min(P_CMAX, P_O_PUSCH + 10 log10(2^mu M_RB) + alpha PL + f)   [dBm]

f is the closed-loop adjustment state of the TPC commands (``tpc_command``,
``tpc_update``); f = 0 is open loop.

P_O_PUSCH is per RB at 15 kHz (hence the 2^mu), PL is the downlink pathloss
estimate of the UE (here the coupling loss to the serving cell, or the
pathloss without antenna gains, see ``PUSCHPowerControl.pathloss_reference``).

The power is split evenly over the PUSCH's resource blocks: the power
spectral density per RB is P_PUSCH - 10 log10(M_RB).
"""

from __future__ import annotations

import numpy as np

from ..config.ul_scenario import PUSCHPowerControl


def pusch_power_dbm(pc: PUSCHPowerControl, p_cmax_dbm: float, m_rb, mu: int,
                    pathloss_db, f_dbm=0.0):
    """Total PUSCH transmit power [dBm], elementwise over ``m_rb``,
    ``pathloss_db`` and the closed-loop state ``f_dbm``."""
    if pc.delta_tf:
        raise NotImplementedError("Delta_TF needs the BPRE of the TB (M2)")
    m_rb = np.asarray(m_rb, float)
    if np.any(m_rb <= 0):
        raise ValueError("m_rb must be positive")
    open_loop = (pc.p0_dbm + 10.0 * np.log10(2.0 ** mu * m_rb)
                 + pc.alpha * np.asarray(pathloss_db, float) + f_dbm)
    return np.minimum(p_cmax_dbm, open_loop)


def power_headroom_db(pc: PUSCHPowerControl, p_cmax_dbm: float, m_rb, mu: int,
                      pathloss_db, f_dbm=0.0):
    """Type-1 power headroom, TS 38.213 clause 7.7.1: P_CMAX minus the
    unclipped PUSCH power (negative when the UE is power limited)."""
    m_rb = np.asarray(m_rb, float)
    return p_cmax_dbm - (pc.p0_dbm + 10.0 * np.log10(2.0 ** mu * m_rb)
                         + pc.alpha * np.asarray(pathloss_db, float) + f_dbm)


def max_rbs_without_clipping(pc: PUSCHPowerControl, p_cmax_dbm: float, mu: int,
                             pathloss_db):
    """Largest M_RB (real-valued) the UE can transmit at the full open-loop
    PSD: 10 log10(2^mu M) = P_CMAX - P0 - alpha PL."""
    x = p_cmax_dbm - pc.p0_dbm - pc.alpha * np.asarray(pathloss_db, float)
    return 10.0 ** (x / 10.0) / 2.0 ** mu


# TS 38.213 Table 7.1.1-1: TPC field of DCI format 0_0 / 0_1 / 2_2 [dB]
TPC_ACCUMULATED = (-1.0, 0.0, 1.0, 3.0)
TPC_ABSOLUTE = (-4.0, -1.0, 1.0, 4.0)


def tpc_command(want_db: float, accumulation: bool = True) -> float:
    """The TPC value the gNB signals: with accumulation, the step closest to
    the wanted change of f; without, the absolute value closest to the
    wanted new f."""
    table = TPC_ACCUMULATED if accumulation else TPC_ABSOLUTE
    return min(table, key=lambda d: (abs(d - want_db), abs(d)))


def tpc_update(f_db: float, delta_db: float, accumulation: bool = True,
               at_max: bool = False, at_min: bool = False) -> float:
    """f(i) after a TPC command, TS 38.213 7.1.1: accumulated, except that a
    positive command is not accumulated when the UE has reached P_CMAX and a
    negative one is not when it has reached its minimum power; absolute,
    f(i) = delta."""
    if not accumulation:
        return float(delta_db)
    if (delta_db > 0 and at_max) or (delta_db < 0 and at_min):
        return float(f_db)
    return float(f_db + delta_db)

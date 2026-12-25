"""Uplink scenario configuration.

An uplink scenario is an ``nrsls`` :class:`~nrsls.config.scenario.ScenarioConfig`
(layout, carrier, users, propagation, antennas -- shared with the downlink
simulator, so DL and UL drops of one seed see the same geometry) plus the
uplink-only settings: UE transmit power, gNB receiver noise figure and the
PUSCH power control of TS 38.213 clause 7.1.

Roles in the uplink: the UE array of ``base.ue_antenna`` transmits and the
gNB panel of ``base.bs_antenna`` receives.  ``base.bs_tx_power_dbm`` and
``base.ue_noise_figure_db`` are downlink quantities; the DL drop still uses
them for association (DL RSRP) and the DL geometry it reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Optional

from nrsls.config.scenario import ScenarioConfig, get_preset

# TS 38.213 clause 7.1.1 / TS 38.331 (p0-AlphaSets): the values alpha may take
ALPHA_VALUES = (0.0, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)


@dataclass
class PUSCHPowerControl:
    """PUSCH power control, TS 38.213 clause 7.1.1.

        P_PUSCH = min(P_CMAX, P0 + 10 log10(2^mu M_RB) + alpha PL + Delta_TF + f)

    ``p0_dbm`` is P_O_PUSCH (nominal + UE-specific) per RB at 15 kHz SCS.
    No 3GPP or ITU-R text prescribes P0 and alpha: TS 38.331 only bounds them,
    and M.2412 and TR 37.910 do not state them.  The defaults (P0 = -86 dBm,
    alpha = 0.9) are among the values that companies used for Dense Urban
    configuration A in the IMT-2020 evaluation; docs/results-m7-realistic-pc.md
    lists the sources and a sensitivity sweep.
    """

    p0_dbm: float = -86.0
    alpha: float = 0.9
    delta_tf: bool = False           # Delta_TF (K_s = 1.25); off in M.2412
    # closed loop (TS 38.213 7.1.1, f(i)): the gNB sends a TPC command in
    # every PUSCH grant to steer the UE's measured PUSCH SINR to
    # tpc_target_sinr_db.  tpc_accumulation=True: tpc-Accumulation enabled,
    # delta in {-1, 0, 1, 3} dB added to f; False: absolute, f = delta in
    # {-4, -1, 1, 4} dB.  The SINR the gNB measures is the sum over layers
    # of the post-MMSE-IRC SINR, averaged over the band (it follows the
    # received power whatever the rank), filtered over transmissions with
    # weight tpc_filter
    closed_loop: bool = False
    tpc_accumulation: bool = True
    tpc_target_sinr_db: float = 15.0
    tpc_filter: float = 0.3
    p_min_dbm: float = -40.0         # UE minimum output power (TS 38.101-1 6.3.1)
    # pathloss PL the UE uses: 'coupling' = the coupling loss to the serving
    # cell (antenna gains included, as in the 3GPP / M.2412 evaluations),
    # 'pathloss' = PL_b + SF + penetration loss only
    pathloss_reference: str = "coupling"
    # error of the UE's pathloss estimate: every UE has a constant error
    # ~ N(0, pl_error_std_db^2) for the whole drop (the higher-layer filtered
    # RSRP of TS 38.213 7.1.1 hardly moves within a run); 0: exact
    pl_error_std_db: float = 0.0
    # what the closed loop steers: 'sinr', the measured PUSCH SINR to
    # tpc_target_sinr_db for every UE; 'power', the UE's power to
    # P0 + alpha PL with the PL the gNB measures on the SRS (the transmit power
    # is known from the power headroom report), which keeps the fractional
    # power control and only removes the UE's estimation error
    tpc_loop: str = "sinr"

    def __post_init__(self):
        if not any(abs(self.alpha - a) < 1e-9 for a in ALPHA_VALUES):
            raise ValueError(f"alpha must be one of {ALPHA_VALUES}")
        if self.pathloss_reference not in ("coupling", "pathloss"):
            raise ValueError("pathloss_reference must be 'coupling' or 'pathloss'")
        if not 0.0 < self.tpc_filter <= 1.0:
            raise ValueError("tpc_filter must be in (0, 1]")
        if self.pl_error_std_db < 0:
            raise ValueError("pl_error_std_db must not be negative")
        if self.tpc_loop not in ("sinr", "power"):
            raise ValueError("tpc_loop must be 'sinr' or 'power'")


@dataclass
class ULScenarioConfig:
    """One uplink deployment: the shared scenario plus uplink settings."""

    base: ScenarioConfig = field(default_factory=lambda: get_preset("system"))
    ue_max_power_dbm: float = 23.0   # P_CMAX (power class 3)
    gnb_noise_figure_db: float = 5.0
    pusch_pc: PUSCHPowerControl = field(default_factory=PUSCHPowerControl)
    # noise bandwidth of the gNB receiver; None: the occupied bandwidth
    noise_bandwidth_hz: Optional[float] = None

    def __post_init__(self):
        if not isinstance(self.base, ScenarioConfig):
            raise TypeError("base must be an nrsls ScenarioConfig")

    @property
    def name(self) -> str:
        return f"{self.base.name} (UL)"

    @property
    def n_tx_ue(self) -> int:
        """UE transmit ports."""
        return self.base.ue_antenna.n_ports

    @property
    def n_rx_gnb(self) -> int:
        """gNB receive ports (TXRUs of the gNB panel)."""
        return self.base.bs_antenna.n_ports

    @property
    def n_rb(self) -> int:
        return self.base.carrier.n_size_grid

    @property
    def bandwidth_hz(self) -> float:
        if self.noise_bandwidth_hz is not None:
            return self.noise_bandwidth_hz
        return self.base.carrier.occupied_bandwidth_hz


def get_ul_preset(name: str, *, ue_max_power_dbm: float = 23.0,
                  gnb_noise_figure_db: float = 5.0,
                  pusch_pc: Optional[PUSCHPowerControl] = None,
                  **base_overrides) -> ULScenarioConfig:
    """An uplink scenario on the ``nrsls`` preset ``name``.

    ``base_overrides`` go to the ``nrsls`` preset (layout, carrier, users,
    antennas); the keyword arguments set the uplink part.
    """
    return ULScenarioConfig(
        base=get_preset(name, **base_overrides),
        ue_max_power_dbm=ue_max_power_dbm,
        gnb_noise_figure_db=gnb_noise_figure_db,
        pusch_pc=pusch_pc if pusch_pc is not None else PUSCHPowerControl())


def with_base(cfg: ULScenarioConfig, **base_overrides) -> ULScenarioConfig:
    """Copy of ``cfg`` with fields of its shared scenario replaced."""
    return replace(cfg, base=replace(cfg.base, **base_overrides))

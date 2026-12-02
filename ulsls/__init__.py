"""ulsls: an NR uplink (PUSCH) system-level simulator for uplink MIMO.

Built on ``nrsls`` (helloheado-ai/NR_DL_SLS), which it imports for the
layout, antennas, TR 38.901 propagation and channels, receiver SINR, link
abstraction, HARQ, link adaptation and KPIs.  See docs/plan.md.

Packages
--------
config   uplink scenario: an nrsls scenario + UE power, gNB NF, PUSCH power control
power    TS 38.213 PUSCH power control
engine   the uplink view of one drop; full-load UL geometry and IoT
"""

from .config.ul_scenario import (ALPHA_VALUES, PUSCHPowerControl,
                                 ULScenarioConfig, get_ul_preset, with_base)
from .engine.drop import ULDrop, generate_ul_drop

__all__ = [
    "ALPHA_VALUES", "PUSCHPowerControl", "ULScenarioConfig", "get_ul_preset",
    "with_base", "ULDrop", "generate_ul_drop",
]

__version__ = "0.1.0"

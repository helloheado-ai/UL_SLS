# NR Uplink System-Level Simulator (`ulsls`)

A multi-cell, multi-UE NR uplink (PUSCH) system-level simulator for
evaluating uplink MIMO: codebook-based (TPMI) and non-codebook precoding,
SU- and MU-MIMO, gNB MMSE-IRC / SIC receivers, uplink power control and
SRS-based link adaptation.

It is the uplink counterpart of
[NR_DL_SLS](https://github.com/helloheado-ai/NR_DL_SLS) and imports its
package `nrsls` (pinned to a commit) for everything that does not depend on
the link direction: layouts, antennas, the calibrated TR 38.901 propagation
and channel model, receiver SINR, link abstraction, HARQ, OLLA and KPIs.
For one seed, the uplink and downlink simulators see the same drop.

- **Plan and milestones:** [`docs/plan.md`](docs/plan.md)
- **Status:** M0 (skeleton) done: uplink scenario configuration and the
  uplink view of a drop, which reproduces the `nrsls` drop bit for bit.

## Install and test

```bash
pip install -e ".[test]"     # pulls nrsls and nrdlsim from GitHub
pytest -q
```

## Quick start

```python
import numpy as np
from ulsls import get_ul_preset, PUSCHPowerControl, generate_ul_drop

cfg = get_ul_preset("du-a", ue_max_power_dbm=23.0,
                    pusch_pc=PUSCHPowerControl(p0_dbm=-86.0, alpha=0.9))
drop = generate_ul_drop(cfg, np.random.default_rng(1))
print(drop.coupling_loss_db.mean(), drop.noise_dbm_per_rb)
```

`get_ul_preset` accepts every `nrsls` preset (`system`, `uma`, `umi`,
`rma`, `inh-open`, `du-a`, ...) and passes other keyword arguments to it.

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
- **M0 (skeleton):** uplink scenario configuration and the uplink view of
  a drop, which reproduces the `nrsls` drop bit for bit.
- **M1 (uplink large scale):** TS 38.213 PUSCH power control, power
  headroom, full-load uplink geometry and IoT; see
  [`docs/results-m1.md`](docs/results-m1.md).
- **M2 (full-buffer SU-MIMO):** TS 38.211 2/4-port TPMI codebooks, SRS-based
  rank / TPMI / MCS selection, power-aware PF scheduler, gNB MMSE-IRC
  against the UEs actually scheduled in other cells, MIESM, HARQ, OLLA.
  Dense Urban A 4x32: 10.35 bit/s/Hz cell SE, 0.53 at the 5th percentile
  (TR 37.910: 9.88 / 9.23 and 0.42 / 0.43); 2x32: 7.94 / 0.47 (7.31 / 7.53
  and 0.37 / 0.34).
- **M3 (realism):** LS SRS estimation at the TS 38.213 SRS power, non-codebook
  PUSCH (UE-side SVD + SRI), coherence subsets, Rel-16 full power. LS SRS
  costs 2-4 % cell SE; non-coherent UEs lose 9-10 %.
- **M4 (UL MU-MIMO):** partner pairing per allocation on the SRS channels,
  joint MMSE-IRC: +23 % cell SE, +19 % at the 5th percentile (LS SRS); see
  [`docs/results-m2-m4.md`](docs/results-m2-m4.md).
- **M5 (traffic and tools):** FTP model 3 with UPT
  ([`docs/results-m5-ftp.md`](docs/results-m5-ftp.md)), the `run_ul_sls.py`
  command line, and a usage guide, [`docs/guide.md`](docs/guide.md).
- **Link-level add-on (`ulsls.lls`):** bit-true NR LDPC (TS 38.212 base
  graphs, RV rate matching) and a PUSCH link simulator with DM-RS LMMSE
  channel estimation and DFT-s-OFDM, used to compare a 28-symbol long PUSCH
  with PUSCH repetition over two slots for cell-edge coverage. A MIB
  link-to-system abstraction calibrated on it runs the same schemes in the
  system simulator's slot loop (coverage mode for UEs below -3 dB); see
  [`docs/results-long-pusch.md`](docs/results-long-pusch.md), and
  [`docs/results-tboms.md`](docs/results-tboms.md) for Rel-17 TBoMS, which with
  DM-RS bundling performs like the long PUSCH. Both keep their cell-edge gain
  with pathloss and DM-RS estimation errors, see
  [`docs/results-tboms-errors.md`](docs/results-tboms-errors.md). Install with
  `pip install -e ".[lls]"`.

- **M7 (realistic power control and receiver):** switchable UE pathloss
  error, a closed loop on received power, and DM-RS channel and covariance
  estimation. Closed loop recovers the 10 % 5th percentile loss of a 3 dB
  pathloss error; with DM-RS channel estimation Dense Urban A 4x32 gives
  9.78 / 0.429, inside the TR 37.910 range; see
  [`docs/results-m7-realistic-pc.md`](docs/results-m7-realistic-pc.md).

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

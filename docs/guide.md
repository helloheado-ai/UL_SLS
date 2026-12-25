# Using `ulsls`

`ulsls` is an NR uplink (PUSCH) system-level simulator. It takes the layout,
antennas, TR 38.901 channel, receiver maths, link abstraction, HARQ and
OLLA from `nrsls` (NR_DL_SLS) and adds the uplink pieces.

## Modules

| Module | What it does | Spec |
| --- | --- | --- |
| `config/ul_scenario.py` | `ULScenarioConfig`: an `nrsls` scenario plus UE power, gNB noise figure, PUSCH power control | TS 38.213 7.1 |
| `engine/drop.py` | the uplink view of one drop (same random draw as `nrsls`) | |
| `power/pusch_pc.py` | PUSCH power, P_CMAX clipping, power headroom, TPC commands and f(i) | TS 38.213 7.1.1, 7.7.1 |
| `engine/geometry.py` | full-load uplink geometry and IoT, multi-drop driver | |
| `phy/codebook_ul.py` | 2- and 4-port uplink TPMI tables with Rel-15 power scaling, coherence subsets, full power | TS 38.211 6.3.1.5, TS 38.214 6.1.1.1 |
| `phy/dmrs.py` | DM-RS based receiver: channel estimation error, sample covariance, SINR of the combiner built from them | TS 38.214 6.2.2 |
| `phy/precoding.py` | TPMI / rank selection, non-codebook SRI selection, SVD reference | TS 38.214 6.1.1.1-2 |
| `engine/ul_fullbuffer.py` | the slot loop: SRS, power-aware PF, MU-MIMO pairing, gNB MMSE-IRC, MIESM, HARQ, OLLA, FTP model 3 | |
| `engine/srs.py` | SRS frequency hopping, long-term received power, noise-aware estimate | TS 38.211 6.4.1.4 |
| `engine/coverage.py` | coverage mode: repetition, TBoMS and 28-symbol long PUSCH for UEs below a SINR threshold | TS 38.214 6.1.2.1, TS 38.212 6.2.5 |

## The slot loop in one paragraph

Every `srs_period_slots` the gNB estimates each UE's channel from its SRS
(ideal, or least squares with noise and interference at the SRS power of
TS 38.213 7.3.1), whitens it with its own time-averaged interference
covariance and picks the rank and precoder: a TPMI from the UE's coherence
subset, an SRI subset of the UE's own SVD precoders (non-codebook), or the
SVD itself. Each slot every cell first serves due HARQ retransmissions, then
runs a power-aware proportional fair allocation over RBGs: giving a
power-limited UE more RBGs lowers its power per RB, which the metric
accounts for. With MU-MIMO, partners join each allocation while the
estimated sum of PF metrics grows. Every scheduled UE transmits at its
PUSCH power; each gNB applies MMSE-IRC against the UEs actually scheduled
in other cells (and its own co-scheduled UEs), and MIESM decides each
transport block.

## Closed-loop power control

With `PUSCHPowerControl(closed_loop=True)` the gNB sends a TPC command in
every new PUSCH grant (TS 38.213 7.1.1). It measures each UE's PUSCH SINR
after MMSE-IRC (summed over layers, averaged over the band, filtered with
weight `tpc_filter`), predicts the SINR of the coming grant at the UE's
current power, and signals the step that brings it closest to
`tpc_target_sinr_db`: {-1, 0, +1, +3} dB added to f with accumulation, or
f = {-4, -1, +1, +4} dB without. A positive step is not accumulated once the
UE is at P_CMAX, nor a negative one at `p_min_dbm`. SRS power follows the
same f. Retransmissions carry no TPC.

`tpc_loop="power"` steers something else: the UE's power, to P0 + alpha PL
with the pathloss the gNB measures itself. It takes the PL from the received
SRS power (filtered with `tpc_filter`) and the transmit power the UE reports in
its power headroom report. The fractional power control keeps its shape and
the loop only removes the UE's own estimation error.

## Estimation errors

All are off by default, and a run without them gives the same numbers as
before they existed. They draw from their own random streams, so two runs
of one seed differ only by the error model.

| Error | Setting | Model |
| --- | --- | --- |
| UE pathloss estimate | `PUSCHPowerControl(pl_error_std_db=3)`, `--pl-error 3` | one N(0, std^2) error per UE, constant over the drop, added to PL (so it enters the power times alpha) |
| SRS channel estimate | `srs_estimation="ls"`, `--srs ls` | least squares with noise and interference at the SRS power |
| SRS, noise-aware | `srs_estimation="lmmse"`, `--srs lmmse` | the same estimate, weighted against its noise with the UE's received power averaged over occasions (`srs_level_forget`), `engine/srs.py` |
| DM-RS channel estimate | `dmrs_estimation="lmmse"`, `--dmrs lmmse` | per layer and frequency point, LMMSE-weighted; noise averaged over `dmrs_avg_rb` RBs (default 2) |
| Interference covariance | `dmrs_covariance="sample"`, `--dmrs-cov sample` | sample covariance of the DM-RS residuals of each RBG, diagonal loading `dmrs_cov_loading` |

For cell-edge UEs, prefer `srs_estimation="lmmse"`, a hopping SRS, or both. A
power-limited UE that sounds the whole band in one symbol is far below the noise, and
the raw estimate then reads noise as signal. `srs_hop_rb=4, srs_symbols=4,
srs_repetition=1` sounds four parts of 4 RBs per occasion at full power
(TS 38.211 6.4.1.4.3).

The SRS costs the PUSCH nothing by default. `srs_cost="same"` takes the SRS symbols from
the PUSCH of every cell. NR has one symbol allocation for all slots of a repetition or
TBoMS, so both slots of such a coverage-mode grant get shorter when one of them has SRS;
`srs_cost="per_slot"` lifts that. SRS between two bundled slots ends the DM-RS bundling
(`shorten_for_srs` in `lls/long_pusch.py`).

With a `coverage_scheme` set, coverage-mode UEs skip the DM-RS channel error of
this table: their link abstraction (`engine/coverage.py`) already contains the
error of the scheme's own DM-RS pattern. The covariance estimate applies to them,
with the DM-RS symbols the scheme has in each slot. The other UEs get both.

## Command line

```bash
# geometry and IoT for a power-control setting
python run_ul_sls.py geometry --preset du-a --drops 10 --jobs 4 --p0 -80 --alpha 0.8

# full-buffer SU-MIMO, codebook-based, realistic SRS
python run_ul_sls.py sim --preset du-a --drops 4 --jobs 4 --srs ls

# non-codebook, MU-MIMO, 2 UE ports
python run_ul_sls.py sim --precoding noncodebook --mu --ue-ports 2 --srs ls

# closed-loop TPC steering the measured PUSCH SINR to 24 dB
python run_ul_sls.py sim --srs ls --closed-loop --tpc-target 24 [--tpc-absolute]

# 3 dB pathloss estimation error, corrected by a loop on the received power,
# with a receiver that estimates channels and covariance from the DM-RS
python run_ul_sls.py sim --srs ls --pl-error 3 --closed-loop --tpc-loop power \
    --dmrs lmmse --dmrs-cov sample

# FTP model 3, 0.5 MB files, 2 files/s per UE, 400 slots
python run_ul_sls.py sim --traffic ftp3 --rate 2 --slots 400 --srs ls

# any other ULFullBufferConfig field
python run_ul_sls.py sim --set srs_period_slots=20 --set mu_max_ues=2
```

## Python

```python
import numpy as np
from ulsls import get_ul_preset, PUSCHPowerControl
from ulsls.engine.ul_fullbuffer import ULFullBufferConfig, run_ul_full_buffer

cfg = get_ul_preset("du-a", pusch_pc=PUSCHPowerControl(p0_dbm=-86, alpha=0.9))
fb = ULFullBufferConfig(precoding="codebook", srs_estimation="ls", mu_mimo=True)
r = run_ul_full_buffer(cfg, fb, n_drops=4, n_jobs=4)
print(r["cell_se"], r["ue_se_p5"])
```

## Run time

One Dense Urban A drop (57 cells, 570 UEs, 32 gNB ports, 200 slots) takes
about 3 to 4 minutes on one core; MU-MIMO adds about 30 %.

## Not modelled yet

Delta_TF, TPC by DCI format 2_2 for UEs without grants, DFT-s-OFDM, UE EVM,
and the UE's transmit power tolerance (TS 38.101-1 6.3.4).

# Realistic power control and receiver: pathloss error, DM-RS estimation

Three questions left open by [M1](results-m1.md), [M2-M4](results-m2-m4.md) and
[M6](results-m6-closed-loop.md):

1. **Are P0 = -86 dBm and alpha = 0.9 reasonable defaults?** Yes, they stay. No
   3GPP or ITU-R text prescribes values, both are among those reported for
   Dense Urban A evaluations, and none of the five alternatives simulated is
   better in both cell and 5th percentile spectral efficiency (SE).
2. **Does closed-loop power control help once the UE's pathloss estimate is
   wrong?** Yes. With a 3 dB error (standard deviation) it recovers a 10 % loss
   at the 5th percentile and a 2 % loss in cell SE. With 6 dB it recovers 30 %
   and 8 %. It has to steer received power, not one SINR target for all UEs.
3. **What does DM-RS channel estimation cost?** 3 % cell SE and 7 % at the 5th
   percentile, which puts 4x32 SU-MIMO at 9.78 / 0.429, inside the TR 37.910
   range. If the interference covariance is estimated from the DM-RS as well,
   it drops to 8.99 / 0.392, below that range.

Setting for every run unless noted: Dense Urban A (57 cells, 10 UEs per cell,
4 GHz, 10 MHz), 4 UE ports, 32 gNB ports, codebook-based SU-MIMO, least
squares SRS, open loop at P0 = -86 dBm and alpha = 0.9, 4 drops of 200 slots
(60 warm-up), seed 1, run 2026-12-24. Brackets are 90 % bootstrap intervals
over UEs, paired because all runs see the same drops. They do not cover the
variation between drops, of which there are only four.

## 1. P0 and alpha

What published evaluations use for Dense Urban A (4 GHz) or a similar case:

| Source | P0 (dBm) | alpha |
| --- | --- | --- |
| [ATIS evaluation group, IMT-2020 assumptions, April 2019](https://www.itu.int/en/ITU-R/study-groups/rsg5/rwp5d/imt-2020/IMT2020Eval/ATIS_IEG_NR_eMBB_SE_Sim_Assumptions_Summary_Apr_9_2019.pdf), Dense Urban A; "mostly based on 3GPP evaluation assumptions", pairing not given | -70, -80, -86, -95, -105 | 0.8, 0.9 |
| [5G-IA evaluation report, February 2020](https://5g-ppp.eu/wp-content/uploads/2020/02/5G-IA-Final-Evaluation-Report-TSDSI-1.pdf), Dense Urban A | -60 | 0.6 |
| [5G-IA evaluation report (EUHT)](https://5g-ppp.eu/wp-content/uploads/2020/02/5G-IA-Final-Evaluation-Report-EUHT-1.pdf), Urban Macro URLLC | -86 | 0.8 |
| M.2412, TR 37.910 main text | not stated | not stated |

TR 37.910 leaves the companies' detailed assumptions to its attachments (Annex
B.4.1), which were not available here, so the exact pairs behind its uplink
table remain unconfirmed.

Full simulator, change against the default:

| P0 / alpha | Cell SE | change (%) | 5th pct UE SE | change (%) | Tx power p50 (dBm) | At P_CMAX (%) | Median IoT (dB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **-86 / 0.9 (default)** | 10.10 | | 0.460 | | 11.2 | 8 | 18.6 |
| -80 / 0.8 | 9.63 | -4.6 [-4.9, -4.3] | 0.483 | +5.0 [+0.8, +8.0] | 7.1 | 1 | 14.9 |
| -60 / 0.6 | 9.75 | -3.5 [-4.0, -2.9] | 0.421 | -8.3 [-11.5, -5.1] | 7.2 | 0 | 15.6 |
| -70 / 0.8 | 10.48 | +3.8 [+3.0, +4.6] | 0.330 | -28.2 [-29.2, -25.4] | 17.3 | 22 | 24.4 |
| -86 / 0.8 | 8.09 | -19.9 [-20.2, -19.5] | 0.433 | -5.9 [-9.1, -1.4] | 1.1 | 0 | 9.4 |
| -95 / 0.9 | 8.29 | -17.9 [-18.3, -17.5] | 0.469 | +2.1 [-1.9, +7.1] | 2.1 | 0 | 10.3 |

- M1 suspected from the 15 to 18 dB of IoT that the default is too aggressive.
  It is not. The gNB has 32 antennas and suppresses much of the interference,
  so settings that cut the IoT by 8 to 9 dB cost 18 to 20 % of the cell
  SE.
- -80 / 0.8 is the closest alternative: 4 dB less IoT and 5 % more at the 5th
  percentile, for 5 % less cell SE.
- P0 = -105 dBm was checked in the large-scale geometry only (6 drops). The
  median uplink geometry falls from 2.3 dB to -1.2 dB (alpha 0.9) and -8.8 dB
  (alpha 0.8), so it was not simulated further.

## 2. Pathloss estimation error, open loop and closed loop

Each UE gets a constant error on its pathloss estimate, N(0, std^2), which
enters its PUSCH and SRS power times alpha. The error stays constant because
the filtered RSRP hardly moves within a 200 ms run.

The standard deviations are assumptions, not spec values. 3 dB stands for RSRP
measurement alone and 6 dB for a poor case that also contains the UE's
transmit power tolerance, whose requirement is ±9 dB in normal conditions
([TS 38.101-1, 6.3.4.2](https://itecspec.com/spec/3gpp-38-101-1-6-3-4-power-control)).

Two closed loops are compared:

- **SINR**: M6's loop, which steers every UE to the same PUSCH SINR, 24 dB.
- **Received power** (new, `tpc_loop="power"`): the gNB measures the pathloss
  itself, from the received SRS power and the UE's power headroom report, and
  steers the UE's power to P0 + alpha PL. UEs keep the targets of
  fractional power control; only their error is removed.

![Cell and 5th percentile spectral efficiency against the pathloss error](m7-pathloss-error.png)

(The vertical axes do not start at zero.)

| Pathloss error (dB) | Power control | Cell SE | 5th pct UE SE | Median UE SE | At P_CMAX (%) | Median IoT (dB) | PUSCH SINR p5 / p50 / p95 (dB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | Open loop | 10.10 | 0.460 | 0.953 | 8 | 18.6 | 19.8 / 24.5 / 30.7 |
| 0 | Closed loop, power | 10.08 | 0.450 | 0.950 | 8 | 18.8 | 19.6 / 24.5 / 30.7 |
| 0 | Closed loop, SINR | 9.71 | 0.468 | 0.938 | 14 | 18.5 | 21.4 / 24.0 / 24.2 |
| 3 | Open loop | 9.90 | 0.413 | 0.920 | 8 | 19.3 | 17.9 / 24.1 / 31.0 |
| 3 | Closed loop, power | 10.08 | 0.454 | 0.952 | 8 | 18.8 | 19.7 / 24.5 / 30.5 |
| 3 | Closed loop, SINR | 9.69 | 0.473 | 0.930 | 14 | 18.4 | 21.3 / 24.0 / 24.1 |
| 6 | Open loop | 9.31 | 0.322 | 0.833 | 13 | 20.7 | 15.2 / 23.6 / 32.6 |
| 6 | Closed loop, power | 10.09 | 0.450 | 0.945 | 8 | 18.8 | 19.7 / 24.5 / 30.6 |
| 6 | Closed loop, SINR | 9.71 | 0.476 | 0.931 | 14 | 18.4 | 21.6 / 24.0 / 24.2 |

Gain of the closed loop over the open loop with the same error (%):

| Pathloss error (dB) | Closed loop | Cell SE | 5th pct UE SE | Median UE SE |
| --- | --- | --- | --- | --- |
| 3 | power | +1.8 [+1.1, +2.5] | +10.0 [+5.6, +12.8] | +3.5 [+1.9, +4.6] |
| 3 | SINR | -2.2 [-3.2, -1.3] | +14.5 [+11.3, +18.1] | +1.1 [-0.6, +2.2] |
| 6 | power | +8.3 [+6.9, +9.7] | +39.5 [+32.4, +49.4] | +13.5 [+11.6, +16.1] |
| 6 | SINR | +4.3 [+2.8, +5.8] | +47.6 [+39.7, +54.8] | +11.8 [+9.7, +14.2] |

- The open loop loses most at the cell edge: a UE that underestimates its
  pathloss sends too little, and those that overestimate raise the IoT for
  everyone (+0.6 dB at 3 dB, +2.1 dB at 6 dB).
- Both closed loops make the result nearly independent of the error. The
  power loop returns to the error-free open loop within the uncertainty. The
  SINR loop is 4 to 6 % better at the 5th percentile, but gives up 4 % cell SE
  because it takes power from the cell-centre UEs.
- M6's conclusion that closed loop brings nothing was therefore a property
  of the exact pathloss, as that document suspected.

## 3. DM-RS channel estimation and TR 37.910

The gNB receiver now combines on a noisy estimate of every layer's channel
(`dmrs_estimation="lmmse"`, `phy/dmrs.py`). The DM-RS see the same interference
as the data, and the noise averages over 2 RBs and the 24 DM-RS REs per RB that
the overhead already charges. A frequency-domain LMMSE filter on an
exponential delay profile reaches 1.3 to 3.3 RBs for allocations of 4 to 8 RBs
at a 240 ns delay spread (typical for outdoor-to-indoor links, which 80 % of
these UEs have), so 2 is a middle value; 1 and 4 bracket it.

Optionally the interference covariance also comes from the DM-RS
(`dmrs_covariance="sample"`): about 88 residual samples per 4-RB RBG for a
32 x 32 matrix, with 1 % diagonal loading, which gave the best cell SE of
the values tried between 0 and 40 % (one small drop).

| Receiver knowledge (SU-MIMO, LS SRS) | 4x32 cell SE | 4x32 5th pct | 2x32 cell SE | 2x32 5th pct |
| --- | --- | --- | --- | --- |
| Ideal | 10.10 | 0.460 | 7.90 | 0.468 |
| DM-RS channel estimate | **9.78** (-3.1 %) | **0.429** (-6.7 %) | **7.87** (-0.4 %) | **0.461** (-1.4 %) |
| DM-RS channel and covariance estimates | 8.99 (-11.0 %) | 0.392 (-14.7 %) | 7.55 (-4.5 %) | 0.442 (-5.5 %) |
| TR 37.910, channel model A / B | 9.88 / 9.23 | 0.42 / 0.43 | 7.31 / 7.53 | 0.37 / 0.34 |

TR 37.910 Table 5.4.1.2.1-2(a), NR FDD, 2 to 3 companies per entry.

- **4x32:** with DM-RS channel estimation both metrics fall inside the TR
  range. With ideal estimation they were 2 to 9 % (cell) and 7 to 10 % (5th
  percentile) above it.
- **2x32:** still 5 to 8 % above the TR cell average and 25 to 36 % above its
  5th percentile. Rank-2 UEs mostly run at the top of the 64QAM table, so
  estimation noise costs them little. The gap has another cause, not yet found.
- **Estimated covariance:** the 4x32 case drops 3 to 9 % below the TR cell
  averages and 7 to 9 % below the 5th percentiles. This is a pessimistic bound:
  each RBG and slot is estimated on its own, with a simple loading. The TR text
  does not say how the companies modelled it.
- The ITU-R requirements (5.4 and 0.15) are met with margin in every case.

| Sensitivity (4x32) | Cell SE | change (%) | 5th pct UE SE | change (%) |
| --- | --- | --- | --- | --- |
| Noise averaged over 1 RB | 9.48 | -6.1 [-6.3, -6.0] | 0.424 | -7.7 [-10.3, -5.5] |
| 2 RBs (default) | 9.78 | -3.1 [-3.3, -2.9] | 0.429 | -6.7 [-8.4, -2.7] |
| 4 RBs | 9.95 | -1.4 [-1.6, -1.3] | 0.445 | -3.1 [-5.0, +0.4] |

| MU-MIMO (4x32) | Cell SE | change (%) | 5th pct UE SE | change (%) |
| --- | --- | --- | --- | --- |
| Ideal | 12.40 | | 0.549 | |
| DM-RS channel estimate | 11.97 | -3.5 [-3.9, -3.1] | 0.501 | -8.9 [-12.3, -3.7] |
| Channel and covariance estimates | 11.07 | -10.7 [-11.1, -10.4] | 0.461 | -16.1 [-19.3, -11.7] |

The MU-MIMO gain in cell SE is unchanged: 22 to 23 % over SU-MIMO with each
receiver.

**All errors together** (3 dB pathloss error, DM-RS channel and covariance
estimates): open loop 8.81 / 0.356, closed loop on received power 8.99 / 0.395.
The closed-loop gain is the same as with the ideal receiver: +2.1 % [+1.3, +2.8]
cell SE and +11.0 % [+6.8, +14.0] at the 5th percentile.

## Checks

- With every error off, the default run reproduces `results/m6_ol.json` UE by UE.
- With infinite pilot energy the DM-RS receiver reproduces the ideal one, for
  SU- and MU-MIMO.
- The receiver model's rate was compared with a symbol-level simulation (1, 2
  and 4 layers on spatially correlated channels, -15 to +5 dB per antenna):
  it agrees within 0.05 bit/s/Hz per layer.

## Not modelled

- Pathloss errors that change during a run, and transmit power tolerance as
  a separate error. The power loop relies on the reported transmit power, so it
  would leave (1 - alpha) of a tolerance error uncorrected.
- The K_PUSCH delay of the TPC command, as in M6.
- Channel variation between the two DM-RS symbols. More than 4 co-scheduled
  layers need double-symbol DM-RS, assumed at the same overhead.
- Rank and TPMI selection that accounts for the DM-RS error (only OLLA reacts).

## Reproduce

```bash
S="python run_ul_sls.py sim --drops 4 --jobs 4 --srs ls"
$S --p0 -80 --alpha 0.8                                             # m7_pc_80_08
$S --pl-error 3                                                     # m7_ol_pl3
$S --pl-error 3 --closed-loop --tpc-loop power                      # m7_clp_pl3
$S --pl-error 3 --closed-loop --tpc-target 24                       # m7_cls_pl3
$S --dmrs lmmse [--mu | --ue-ports 2 | --set dmrs_avg_rb=1]         # m7_dmrs*
$S --dmrs lmmse --dmrs-cov sample                                   # m7_dmrs_cov
python examples/compare_runs.py results/m6_ol.json results/m7_*.json
python examples/realistic_pc_plot.py
```

# Closed-loop PUSCH power control

Dense Urban A (TR 37.910 configuration A), 57 cells, 10 UEs per cell, 4 UE
ports, 32 gNB ports, codebook-based PUSCH with full-coherent TPMIs, least
squares SRS, 4 drops of 200 slots (60 warm-up). Open loop is P0 = -86 dBm,
alpha = 0.9. The closed-loop runs use the same P0 and alpha, plus a TPC
command in every new grant that steers the gNB's measured PUSCH SINR to the
target (`--closed-loop --tpc-target X`, see [guide.md](guide.md)).

"PUSCH SINR" is what the TPC loop measures: the post-MMSE-IRC SINR summed
over layers and averaged over the band, per UE (mean over its new
transmissions). f is each UE's closed-loop state at the end of the run.

## SU-MIMO

| Run | Cell SE (bit/s/Hz) | 5th pct UE SE | Median UE SE | BLER | Tx power p5 / p50 / p95 (dBm) | At P_CMAX | Median IoT (dB) | PUSCH SINR p5 / p50 / p95 (dB) | f p5 / p50 / p95 (dB) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Open loop | 10.10 | 0.460 | 0.953 | 0.094 | -4.7 / 11.2 / 23.0 | 8 % | 18.6 | 19.8 / 24.5 / 30.7 | 0 |
| Closed loop, target 20 dB | 7.87 | 0.445 | 0.747 | 0.115 | -18.8 / 2.2 / 17.6 | 3 % | 10.7 | 19.8 / 20.0 / 20.1 | -17 / -10 / -5 |
| Closed loop, target 24 dB | 9.71 | 0.468 | 0.938 | 0.094 | -10.4 / 10.9 / 23.0 | 14 % | 18.5 | 21.4 / 24.0 / 24.2 | -9 / -1 / +4 |
| Closed loop, target 28 dB | 10.14 | 0.299 | 0.949 | 0.075 | -0.1 / 20.2 / 23.0 | 43 % | 26.2 | 15.6 / 27.8 / 28.1 | 0 / +7 / +13 |
| Absolute TPC, target 24 dB | 9.80 | 0.469 | 0.946 | 0.087 | -7.3 / 11.2 / 23.0 | 15 % | 18.6 | 21.2 / 24.0 / 27.8 | -4 / -1 / +4 |

TPC command mix with accumulation (-1 / 0 / +1 / +3 dB): 22 / 63 / 14 / 1 %
at 20 dB, 21 / 51 / 20 / 9 % at 24 dB and 14 / 33 / 20 / 33 % at 28 dB.

## MU-MIMO

| Run | Cell SE | 5th pct UE SE | Median UE SE | Tx power p50 (dBm) | At P_CMAX | Median IoT (dB) | PUSCH SINR p5 / p50 / p95 (dB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Open loop | 12.40 | 0.549 | 1.193 | 12.2 | 10 % | 20.9 | 18.8 / 23.9 / 29.3 |
| Closed loop, target 24 dB | 12.22 | 0.455 | 1.222 | 13.1 | 19 % | 21.8 | 18.0 / 24.0 / 24.1 |

## What it shows

1. The loop works as specified. With accumulation, the measured SINR
   collapses onto the target within the 60 warm-up slots: at 20 dB the
   5th to 95th percentile spread is 0.3 dB, against 11 dB in open loop.
   Absolute TPC can move f only within -4 to +4 dB, so it leaves the tails
   open (21 to 28 dB).
2. A single SINR target for every UE does not beat the open loop here. It
   equalises SINR, which takes power from the cell-centre UEs that carry
   most of the throughput (target 20 dB: -22 % cell SE). Raising the target
   pushes cell-edge UEs to P_CMAX and lifts IoT for everyone (target 28 dB:
   IoT +7.6 dB, 5th percentile -35 %). The target at the open-loop median
   (24 dB) lands close to the open loop: -4 % cell SE, +2 % at the 5th
   percentile.
3. With MU-MIMO the same target costs 17 % at the 5th percentile. A
   co-scheduled UE's SINR includes its partners' residual interference, so
   the loop answers MU pairing with more power.
4. Why closed loop cannot gain much in this model: the UE's open-loop
   pathloss estimate is exact (coupling loss, no RSRP measurement error, no
   PA or gain error, no fast-fading mismatch on the large-scale estimate).
   In the real system the closed loop corrects those errors. Here it can
   only move the operating point, which is a per-UE target choice.
   [results-m7-realistic-pc.md](results-m7-realistic-pc.md) adds a pathloss
   error, and there closed loop does gain.

## Not modelled

TPC by DCI format 2_2 (group TPC for UEs without grants), the K_PUSCH
delay between the command and the transmission (the command applies to the
transmission it schedules, as in TS 38.213 7.1.1, and uses the SINR measured
up to the previous slot), TPC on retransmissions, open-loop estimation
error, and per-UE or pathloss-dependent SINR targets.

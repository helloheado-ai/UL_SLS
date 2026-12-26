# TBoMS vs long PUSCH vs PUSCH repetition over two slots

Study date 2026-12-24. Question: what does Rel-17 TBoMS (one TB over multiple
slots) give a power-limited cell-edge UE, and does a 28-symbol long PUSCH still
add anything over it? This extends
[`results-long-pusch.md`](results-long-pusch.md) with TBoMS and with 24 drops
instead of 8 at system level. The system runs here use an exact pathloss and an ideal
receiver outside coverage mode; [`results-tboms-errors.md`](results-tboms-errors.md)
repeats them with estimation errors, and the gains hold.

## Bottom line

- **TBoMS with DM-RS bundling performs like the 28-symbol long PUSCH.** With
  the same four DM-RS they are within 0.05 dB at link level. At system level
  their cell-edge throughput, outage and bits per grant are the same within the
  confidence intervals.
- **What a long PUSCH adds over bundled TBoMS is freedom in where the DM-RS
  go.** With the best format for each case, that is worth -0.05 to +0.12 dB. The
  0.12 dB is at a high code rate and 120 km/h, where three DM-RS over 28
  symbols fit best.
- **TBoMS without DM-RS bundling is close to Rel-15 repetition.** The two are
  within 0.02 dB at per-slot code rates 0.19 and 0.37, and TBoMS is about 0.2 dB
  better at 0.66. Bundling adds 0.14-0.27 dB.
- **Cell edge at system level** (UMa, UEs below -3 dB predicted SINR), change in
  5th-percentile throughput against Rel-15 repetition, with 90 % intervals:
  bundled TBoMS +66 % (+45 to +70), long PUSCH with 4 DM-RS +60 % (+48 to +71),
  bundled repetition +31 % (+18 to +40), TBoMS without bundling +11 % (-6 to
  +23). Cell throughput moves by at most 0.3 % and the median edge UE by at
  most about 3 %.
- **The edge advantage over bundled repetition is mostly a transport-block-size
  effect, not a link gain.** At the lowest MCS a two-slot TB carries twice the
  bits of a repeated one-slot TB, and HARQ makes up the energy. From -10 dB
  upward the two deliver the same within 10 %. This holds for the long PUSCH
  numbers of the earlier study too.
- **TBoMS with one DM-RS per slot and no bundling is a poor choice at the
  edge.** Its 5th-percentile throughput is 59 % below Rel-15 repetition. The link
  abstraction overstates that loss, but the decoder shows the same sign for the
  two lower payloads (0.15-0.23 dB worse at 3 km/h, 0.75 dB at 120 km/h).

## Scenario and schemes

Everything not listed here is as in
[`results-long-pusch.md`](results-long-pusch.md): 10 PRB at 23 dBm,
DFT-s-OFDM QPSK, 1T4R, TDL-C 300 ns, 3.5 GHz, 30 kHz, bit-true NR LDPC,
DM-RS LMMSE channel estimation, and the TBS of a one-slot PUSCH at MCS 2 / 5 /
9 (552 / 1064 / 1928 bits, per-slot code rate 0.19 / 0.37 / 0.66) sent over two
slots.

| | PUSCH repetition | TBoMS (Rel-17) | Long PUSCH (not in NR) |
| --- | --- | --- | --- |
| Rate matching | per slot, RV 0 then RV 2 | one RV over both slots: slot 2 continues reading the circular buffer where slot 1 stopped | one RV over all 28 symbols |
| Bit interleaver | per slot | per slot | over all 28 symbols |
| DM-RS | one-slot positions in each slot | one-slot positions in each slot | anywhere in the 28 symbols (4, 3 or 2 DM-RS) |
| Channel estimation | per slot, or joint with Rel-17 DM-RS bundling | per slot, or joint with Rel-17 DM-RS bundling | joint |
| TBS (system level) | from one slot | from both slots | from all 28 symbols |
| HARQ retransmission | next two RVs | next RV | next RV |

The TBoMS rate matching follows TS 38.212 (Rel-17) clause 6.2.5: k0 of the
first slot comes from the RV table, and each later slot starts at
(k0' + H + tau) mod N_cb, the bit after the last one of the previous slot.
"pos1" means DM-RS at symbols 2 and 11 of each slot, "pos0" at symbol 2 only.

A bundled TBoMS with pos1 and the long PUSCH with 4 DM-RS send the same coded
bits with DM-RS in the same places. Only the interleaver differs.

## Link level

![Link gains](tboms-link-gain.png)

Gain in required SNR at 10 % BLER over Rel-15 repetition ("Rep x2, pos1"), in
dB, with the 90 % interval. This is a new run: 5,000 TBs per point, three SNR
points around 10 % BLER, the same channel and noise for every scheme, and a
bootstrap over blocks of 50 TBs.

| Comparison | MCS 2, 3 km/h | MCS 2, 120 km/h | MCS 5, 3 km/h | MCS 5, 120 km/h | MCS 9, 3 km/h | MCS 9, 120 km/h |
| --- | --- | --- | --- | --- | --- | --- |
| Rep x2, pos1, bundled | +0.28 (+0.26 to +0.31) | +0.20 (+0.18 to +0.22) | +0.21 (+0.19 to +0.24) | +0.17 (+0.15 to +0.19) | +0.14 (+0.12 to +0.16) | +0.15 (+0.14 to +0.17) |
| Rep x2, pos0, bundled | +0.31 (+0.29 to +0.33) | -0.09 (-0.12 to -0.07) | +0.29 (+0.27 to +0.32) | -0.05 (-0.07 to -0.03) | +0.45 (+0.43 to +0.46) | +0.17 (+0.15 to +0.19) |
| TBoMS x2, pos1 | +0.02 (-0.01 to +0.04) | -0.01 (-0.03 to +0.01) | +0.02 (-0.01 to +0.04) | -0.01 (-0.03 to +0.00) | +0.21 (+0.19 to +0.22) | +0.17 (+0.16 to +0.19) |
| TBoMS x2, pos1, bundled | +0.29 (+0.26 to +0.31) | +0.20 (+0.18 to +0.22) | +0.23 (+0.20 to +0.26) | +0.17 (+0.15 to +0.18) | +0.36 (+0.34 to +0.37) | +0.31 (+0.29 to +0.33) |
| TBoMS x2, pos0, bundled | +0.30 (+0.27 to +0.32) | -0.08 (-0.11 to -0.05) | +0.26 (+0.24 to +0.29) | -0.06 (-0.08 to -0.04) | +0.59 (+0.58 to +0.61) | +0.30 (+0.28 to +0.32) |
| Long 28, 4 DM-RS | +0.29 (+0.27 to +0.32) | +0.16 (+0.14 to +0.18) | +0.22 (+0.19 to +0.24) | +0.15 (+0.13 to +0.16) | +0.35 (+0.33 to +0.37) | +0.33 (+0.31 to +0.34) |
| Long 28, 3 DM-RS | +0.36 (+0.34 to +0.39) | +0.13 (+0.11 to +0.16) | +0.30 (+0.28 to +0.33) | +0.15 (+0.13 to +0.17) | +0.52 (+0.50 to +0.54) | +0.43 (+0.41 to +0.45) |
| Long 28, 2 DM-RS | +0.33 (+0.31 to +0.35) | -0.05 (-0.07 to -0.02) | +0.30 (+0.28 to +0.32) | +0.04 (+0.03 to +0.07) | +0.61 (+0.59 to +0.63) | +0.42 (+0.41 to +0.44) |

The same data as one-factor comparisons (positive: the first scheme is
better):

| Comparison | MCS 2, 3 km/h | MCS 2, 120 km/h | MCS 5, 3 km/h | MCS 5, 120 km/h | MCS 9, 3 km/h | MCS 9, 120 km/h |
| --- | --- | --- | --- | --- | --- | --- |
| TBoMS pos1 vs repetition pos1 (coding only) | +0.02 (-0.01 to +0.04) | -0.01 (-0.03 to +0.01) | +0.02 (-0.01 to +0.04) | -0.01 (-0.03 to +0.00) | +0.21 (+0.19 to +0.22) | +0.17 (+0.16 to +0.19) |
| TBoMS pos1 bundled vs repetition pos1 bundled (coding only) | +0.00 (-0.02 to +0.02) | +0.00 (-0.02 to +0.02) | +0.01 (-0.01 to +0.04) | -0.00 (-0.02 to +0.02) | +0.22 (+0.20 to +0.23) | +0.16 (+0.15 to +0.18) |
| TBoMS pos0 bundled vs repetition pos0 bundled (coding only) | -0.01 (-0.03 to +0.01) | +0.01 (-0.01 to +0.04) | -0.03 (-0.05 to -0.01) | -0.01 (-0.03 to +0.01) | +0.15 (+0.13 to +0.16) | +0.13 (+0.11 to +0.14) |
| TBoMS pos1: bundled vs not (joint estimation) | +0.27 (+0.25 to +0.29) | +0.21 (+0.19 to +0.23) | +0.21 (+0.19 to +0.23) | +0.18 (+0.16 to +0.20) | +0.15 (+0.13 to +0.17) | +0.14 (+0.12 to +0.16) |
| Long 4 DM-RS vs TBoMS pos1 bundled (interleaver) | +0.01 (-0.01 to +0.03) | -0.05 (-0.07 to -0.02) | -0.01 (-0.04 to +0.01) | -0.02 (-0.04 to -0.00) | -0.01 (-0.02 to +0.01) | +0.01 (-0.01 to +0.03) |
| Long 2 DM-RS vs TBoMS pos0 bundled (DM-RS position) | +0.03 (+0.00 to +0.06) | +0.03 (+0.01 to +0.06) | +0.04 (+0.01 to +0.07) | +0.10 (+0.08 to +0.13) | +0.02 (-0.00 to +0.04) | +0.13 (+0.11 to +0.14) |
| Long 3 DM-RS vs TBoMS pos1 bundled (DM-RS density) | +0.08 (+0.05 to +0.10) | -0.07 (-0.10 to -0.05) | +0.07 (+0.05 to +0.10) | -0.01 (-0.03 to +0.01) | +0.16 (+0.14 to +0.18) | +0.12 (+0.10 to +0.14) |

Reading:

- **Coding.** TBoMS and repetition send the same coded bits when the two slots
  together read the whole circular buffer, that is, when the rate over both
  slots is at or below the mother code rate (0.2 for these block sizes): RV 0
  plus RV 2 already is incremental redundancy. This is the case at per-slot
  rates 0.19 and 0.37, and the difference there is within 0.03 dB. At 0.66 the
  two slots hold only 56 % of the buffer. Repetition then leaves a gap in it and
  TBoMS reads on without one, which is worth 0.13-0.22 dB.
- **Joint channel estimation.** Bundling is worth 0.14-0.27 dB for TBoMS, as it
  is for repetition. TBoMS without bundling does not get it.
- **Interleaver.** Interleaving over 28 symbols instead of per slot changes
  nothing (within 0.05 dB). Bundled TBoMS with pos1 is the 4-DM-RS long PUSCH.
- **DM-RS placement.** This is all that a long PUSCH adds to a bundled
  TBoMS. Spreading two DM-RS evenly (symbols 6 and 20) instead of at symbol 2
  of each slot gains 0.02-0.04 dB at 3 km/h and 0.03-0.13 dB at 120 km/h. Three
  DM-RS, which TBoMS cannot do, gain up to 0.16 dB over the pos1 format.
  With the best format picked for each case, the long PUSCH leads by
  -0.05 to +0.12 dB.

### Full BLER curves

The four TBoMS schemes were also run on the 12 cases of the earlier study, on
its channel and noise realisations (1,000 TBs per point, reproduced from its
random stream). Each cell gives the SNR at 10 % BLER in dB, and in brackets the
gain over Rel-15 repetition. Rows other than TBoMS are the earlier results.

MCS 2 (TBS 552)

| Scheme | 3 km/h, ideal CE | 3 km/h | 30 km/h | 120 km/h |
| --- | --- | --- | --- | --- |
| 1 slot, pos1 | -7.87 (-3.25) | -7.07 (-2.75) | -7.03 (-2.83) | -6.94 (-3.18) |
| Rep x2, pos1 | -11.12 | -9.83 | -9.86 | -10.12 |
| Rep x2, pos0 | -11.53 (+0.41) | -9.65 (-0.18) | -9.73 (-0.13) | -9.36 (-0.76) |
| Rep x2, pos1, bundled | -11.07 (-0.05) | -10.09 (+0.26) | -10.05 (+0.19) | -10.27 (+0.15) |
| Rep x2, pos0, bundled | -11.42 (+0.30) | -10.10 (+0.27) | -10.14 (+0.28) | -10.00 (-0.12) |
| TBoMS x2, pos1 | -11.04 (-0.07) | -9.82 (-0.01) | -9.96 (+0.10) | -10.13 (+0.01) |
| TBoMS x2, pos0 | -11.46 (+0.34) | -9.60 (-0.23) | -9.71 (-0.15) | -9.37 (-0.75) |
| TBoMS x2, pos1, bundled | -11.09 (-0.03) | -10.09 (+0.26) | -10.06 (+0.19) | -10.30 (+0.18) |
| TBoMS x2, pos0, bundled | -11.45 (+0.34) | -10.12 (+0.29) | -10.13 (+0.27) | -10.00 (-0.12) |
| Long 28, 4 DM-RS | -11.07 (-0.05) | -10.07 (+0.24) | -10.08 (+0.22) | -10.24 (+0.12) |
| Long 28, 3 DM-RS | -11.31 (+0.19) | -10.14 (+0.31) | -10.12 (+0.26) | -10.26 (+0.14) |
| Long 28, 2 DM-RS | -11.44 (+0.32) | -10.15 (+0.32) | -10.11 (+0.25) | -10.01 (-0.11) |

MCS 5 (TBS 1064)

| Scheme | 3 km/h, ideal CE | 3 km/h | 30 km/h | 120 km/h |
| --- | --- | --- | --- | --- |
| 1 slot, pos1 | -4.28 (-3.79) | -3.95 (-3.53) | -3.97 (-3.49) | -3.88 (-3.78) |
| Rep x2, pos1 | -8.07 | -7.48 | -7.46 | -7.66 |
| Rep x2, pos0 | -8.41 (+0.34) | -7.37 (-0.11) | -7.31 (-0.15) | -6.99 (-0.67) |
| Rep x2, pos1, bundled | -8.09 (+0.02) | -7.63 (+0.15) | -7.59 (+0.13) | -7.80 (+0.14) |
| Rep x2, pos0, bundled | -8.40 (+0.33) | -7.74 (+0.26) | -7.62 (+0.16) | -7.58 (-0.07) |
| TBoMS x2, pos1 | -8.06 (-0.01) | -7.42 (-0.06) | -7.47 (+0.01) | -7.59 (-0.07) |
| TBoMS x2, pos0 | -8.40 (+0.33) | -7.33 (-0.15) | -7.32 (-0.14) | -6.92 (-0.74) |
| TBoMS x2, pos1, bundled | -8.02 (-0.05) | -7.61 (+0.13) | -7.62 (+0.16) | -7.83 (+0.17) |
| TBoMS x2, pos0, bundled | -8.33 (+0.26) | -7.74 (+0.26) | -7.65 (+0.19) | -7.55 (-0.11) |
| Long 28, 4 DM-RS | -8.01 (-0.06) | -7.66 (+0.18) | -7.60 (+0.14) | -7.79 (+0.13) |
| Long 28, 3 DM-RS | -8.18 (+0.11) | -7.72 (+0.24) | -7.65 (+0.19) | -7.83 (+0.17) |
| Long 28, 2 DM-RS | -8.38 (+0.31) | -7.71 (+0.23) | -7.65 (+0.19) | -7.67 (+0.01) |

MCS 9 (TBS 1928)

| Scheme | 3 km/h, ideal CE | 3 km/h | 30 km/h | 120 km/h |
| --- | --- | --- | --- | --- |
| 1 slot, pos1 | -0.20 (-4.54) | -0.11 (-4.31) | -0.05 (-4.30) | -0.02 (-4.59) |
| Rep x2, pos1 | -4.74 | -4.42 | -4.35 | -4.61 |
| Rep x2, pos0 | -5.26 (+0.52) | -4.57 (+0.15) | -4.51 (+0.16) | -4.04 (-0.57) |
| Rep x2, pos1, bundled | -4.79 (+0.05) | -4.57 (+0.16) | -4.54 (+0.19) | -4.75 (+0.14) |
| Rep x2, pos0, bundled | -5.25 (+0.51) | -4.92 (+0.50) | -4.74 (+0.39) | -4.74 (+0.13) |
| TBoMS x2, pos1 | -4.95 (+0.21) | -4.62 (+0.20) | -4.57 (+0.22) | -4.82 (+0.22) |
| TBoMS x2, pos0 | -5.44 (+0.70) | -4.79 (+0.38) | -4.70 (+0.35) | -4.16 (-0.44) |
| TBoMS x2, pos1, bundled | -5.00 (+0.26) | -4.81 (+0.40) | -4.65 (+0.29) | -4.89 (+0.28) |
| TBoMS x2, pos0, bundled | -5.44 (+0.70) | -5.02 (+0.61) | -4.88 (+0.53) | -4.85 (+0.24) |
| Long 28, 4 DM-RS | -5.02 (+0.28) | -4.77 (+0.36) | -4.67 (+0.32) | -4.88 (+0.28) |
| Long 28, 3 DM-RS | -5.22 (+0.48) | -4.91 (+0.49) | -4.81 (+0.46) | -5.00 (+0.39) |
| Long 28, 2 DM-RS | -5.42 (+0.68) | -5.07 (+0.65) | -4.95 (+0.59) | -5.01 (+0.40) |

### Link budget

Mapping the TBoMS curves on the UMa geometry of the earlier study (20 drops,
full load, 10 PRB at 23 dBm; `results/tboms/sls_mapping.json`):

| Case | Rep x2 pos1 | TBoMS pos1 | TBoMS pos1 bundled | TBoMS pos0 bundled | Long 28, 2 DM-RS |
| --- | --- | --- | --- | --- | --- |
| MCS 2, 3 km/h | 136.3 / 83.9 % | 136.3 / 83.9 % | 136.5 / 84.4 % | 136.6 / 84.5 % | 136.6 / 84.6 % |
| MCS 5, 3 km/h | 133.9 / 79.9 % | 133.9 / 79.7 % | 134.0 / 80.2 % | 134.2 / 80.4 % | 134.1 / 80.4 % |
| MCS 5, 120 km/h | 134.1 / 80.3 % | 134.0 / 80.2 % | 134.3 / 80.6 % | 134.0 / 80.1 % | 134.1 / 80.4 % |
| MCS 9, 3 km/h | 130.9 / 73.4 % | 131.1 / 73.9 % | 131.2 / 74.3 % | 131.5 / 74.8 % | 131.5 / 74.9 % |

Each cell is the MCL in dB and the share of UEs in coverage (BLER at or below
10 %) at full load.

## System level

The set-up is that of the earlier study: 57-cell UMa, 20 MHz at 3.5 GHz, 1T4R,
full buffer, 400 slots per drop (60 warm-up), coverage mode for UEs whose grant
predicts less than -3 dB (about 20 % of UEs), QPSK from MCS table 3, up to four
HARQ transmissions, power control as on `main` (P0 -86 dBm, alpha 0.9). There
are 24 drops per scheme, 13,680 UEs, about 2,700 of them in coverage mode. Drops
0-7 are the eight drops of the earlier study. Of the 48 stored runs of that study
that were repeated here, 41 match UE by UE. The other 7 differ (cell throughput
within 0.3 %), most likely because single-precision rounding in the faster
channel code flipped one decoding draw, after which the run takes another random
path.

TBoMS sizes its TB from both slots and uses one RV per transmission. The
retransmission repeats the whole TBoMS with the next RV.

| Scheme | Cell throughput (Mbit/s) | Coverage UEs 5th pct (kbit/s) | 10th pct | median | below 10 kbit/s | below 50 kbit/s | bits per grant | first-tx BLER | residual BLER |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 slot, pos1 | 48.20 | 13.8 | 41.9 | 770 | 4.3 % | 11.5 % | 94 | 0.246 | 0.0493 |
| Rep x2, pos1 | 48.21 | 14.6 | 35.0 | 784 | 4.0 % | 11.6 % | 194 | 0.198 | 0.0290 |
| Rep x2, pos1, bundled | 48.33 | 19.2 | 48.7 | 787 | 3.0 % | 10.1 % | 216 | 0.183 | 0.0183 |
| Rep x2, pos0, bundled | 48.25 | 16.0 | 37.2 | 780 | 3.8 % | 11.1 % | 208 | 0.196 | 0.0278 |
| TBoMS x2, pos1 | 48.28 | 16.2 | 46.6 | 777 | 3.9 % | 10.6 % | 211 | 0.228 | 0.0411 |
| TBoMS x2, pos0 | 48.13 | 5.9 | 35.5 | 775 | 5.9 % | 12.0 % | 191 | 0.262 | 0.0741 |
| TBoMS x2, pos1, bundled | 48.37 | 24.1 | 52.8 | 775 | 3.0 % | 9.6 % | 229 | 0.209 | 0.0276 |
| TBoMS x2, pos0, bundled | 48.33 | 17.8 | 49.7 | 775 | 3.8 % | 10.1 % | 228 | 0.225 | 0.0407 |
| Long 28, 4 DM-RS | 48.37 | 23.3 | 52.4 | 774 | 3.0 % | 9.6 % | 229 | 0.208 | 0.0271 |
| Long 28, 3 DM-RS | 48.36 | 21.1 | 52.3 | 758 | 3.3 % | 9.6 % | 233 | 0.212 | 0.0306 |
| Long 28, 2 DM-RS | 48.35 | 18.0 | 50.8 | 776 | 3.7 % | 9.9 % | 226 | 0.226 | 0.0403 |

UE throughputs are for the coverage-mode UEs, in kbit/s. "1 slot" sends a new TB
per slot, so its bits per grant are per slot.

![System gains](tboms-system-gain.png)

Change against Rel-15 repetition in %, with the 90 % interval of a paired
bootstrap over the drops (outage share: change in percentage points):

| Scheme | 5th pct | 10th pct | median | below 50 kbit/s (points) | cell |
| --- | --- | --- | --- | --- | --- |
| 1 slot, pos1 | -5.2 (-25.2 to +6.1) | +19.5 (+4.8 to +27.5) | -1.8 (-2.9 to +0.4) | -0.1 (-0.5 to +0.2) | -0.0 (-0.1 to +0.1) |
| Rep x2, pos1, bundled | +31.5 (+18.0 to +39.7) | +39.0 (+23.7 to +46.8) | +0.5 (-1.1 to +1.9) | -1.5 (-2.0 to -1.0) | +0.3 (+0.2 to +0.3) |
| Rep x2, pos0, bundled | +10.2 (-0.2 to +13.3) | +6.1 (+0.8 to +15.0) | -0.4 (-2.0 to +1.6) | -0.5 (-0.7 to -0.2) | +0.1 (+0.0 to +0.2) |
| TBoMS x2, pos1 | +11.1 (-5.9 to +23.3) | +33.1 (+14.0 to +39.4) | -0.9 (-2.0 to +0.9) | -1.0 (-1.5 to -0.6) | +0.1 (+0.1 to +0.2) |
| TBoMS x2, pos0 | -59.3 (-76.9 to -42.1) | +1.3 (-10.4 to +6.1) | -1.1 (-2.7 to +0.3) | +0.4 (-0.1 to +0.9) | -0.2 (-0.3 to -0.1) |
| TBoMS x2, pos1, bundled | +65.5 (+45.4 to +69.8) | +50.7 (+31.0 to +61.8) | -1.0 (-2.2 to +1.0) | -2.0 (-2.5 to -1.5) | +0.3 (+0.3 to +0.4) |
| TBoMS x2, pos0, bundled | +22.1 (-2.1 to +37.8) | +42.0 (+23.8 to +52.8) | -1.1 (-3.0 to +1.6) | -1.6 (-2.1 to -1.1) | +0.3 (+0.2 to +0.3) |
| Long 28, 4 DM-RS | +60.2 (+48.0 to +70.9) | +49.5 (+32.2 to +61.6) | -1.2 (-2.2 to +0.9) | -2.0 (-2.6 to -1.5) | +0.3 (+0.2 to +0.4) |
| Long 28, 3 DM-RS | +44.9 (+33.5 to +54.5) | +49.4 (+32.0 to +60.9) | -3.3 (-4.7 to -0.7) | -2.0 (-2.5 to -1.5) | +0.3 (+0.2 to +0.4) |
| Long 28, 2 DM-RS | +23.6 (+5.7 to +36.9) | +45.1 (+23.8 to +51.8) | -1.0 (-2.4 to +0.8) | -1.7 (-2.2 to -1.2) | +0.3 (+0.2 to +0.4) |

Change against bundled TBoMS with pos1:

| Scheme | 5th pct | 10th pct | median | below 50 kbit/s (points) | cell |
| --- | --- | --- | --- | --- | --- |
| 1 slot, pos1 | -42.7 (-51.2 to -31.5) | -20.7 (-24.4 to -17.7) | -0.7 (-2.3 to +1.2) | +1.9 (+1.5 to +2.2) | -0.3 (-0.4 to -0.3) |
| Rep x2, pos1 | -39.6 (-41.1 to -31.2) | -33.6 (-38.2 to -23.7) | +1.0 (-1.0 to +2.2) | +2.0 (+1.5 to +2.5) | -0.3 (-0.4 to -0.3) |
| Rep x2, pos1, bundled | -20.6 (-24.7 to -7.1) | -7.8 (-21.6 to +2.7) | +1.5 (-0.6 to +2.7) | +0.5 (+0.1 to +0.9) | -0.1 (-0.2 to -0.0) |
| Rep x2, pos0, bundled | -33.4 (-36.8 to -27.9) | -29.6 (-34.3 to -14.2) | +0.6 (-1.0 to +2.3) | +1.5 (+1.1 to +2.0) | -0.3 (-0.4 to -0.2) |
| TBoMS x2, pos1 | -32.9 (-38.9 to -20.7) | -11.7 (-17.9 to -9.7) | +0.2 (-1.3 to +1.6) | +1.0 (+0.7 to +1.2) | -0.2 (-0.3 to -0.1) |
| TBoMS x2, pos0 | -75.4 (-84.3 to -62.8) | -32.8 (-41.9 to -28.5) | -0.1 (-2.2 to +1.1) | +2.4 (+2.0 to +2.8) | -0.5 (-0.6 to -0.4) |
| TBoMS x2, pos0, bundled | -26.2 (-35.5 to -14.5) | -5.8 (-9.8 to -2.1) | -0.0 (-2.2 to +1.7) | +0.4 (+0.2 to +0.6) | -0.1 (-0.2 to -0.0) |
| Long 28, 4 DM-RS | -3.2 (-5.8 to +8.9) | -0.8 (-2.2 to +3.3) | -0.1 (-1.1 to +1.3) | -0.0 (-0.3 to +0.2) | -0.0 (-0.1 to +0.1) |
| Long 28, 3 DM-RS | -12.4 (-15.3 to -2.1) | -0.8 (-3.8 to +3.5) | -2.3 (-4.0 to -0.4) | +0.0 (-0.3 to +0.3) | -0.0 (-0.1 to +0.0) |
| Long 28, 2 DM-RS | -25.3 (-31.9 to -13.0) | -3.7 (-11.1 to -1.7) | +0.0 (-1.9 to +1.4) | +0.3 (+0.1 to +0.5) | -0.0 (-0.1 to +0.0) |


Reading:

- **Bundled TBoMS and the 4-DM-RS long PUSCH are the same scheme for the
  system.** The intervals of their difference span zero for every KPI (5th
  percentile -6 to +9 %).
- **More DM-RS win at the edge.** The 5th-percentile UE sits near the lowest
  MCS, where channel estimation limits the link. pos1 beats pos0, and four DM-RS
  beat three or two in the long PUSCH. This is the opposite of the link-level
  ranking at higher SNR, where fewer DM-RS leave more data REs. Part of it is the
  link abstraction, which favours dense DM-RS by 0.1-0.2 dB (below) and was not
  checked against the decoder at the lowest SINRs, about -14 dB.
- **More drops confirm the earlier study's direction and narrow its numbers.**
  Long PUSCH with 4 DM-RS: +60 % at the 5th percentile (was +64 %). With 3
  DM-RS: +45 % (was +56 %). Bundled repetition: +31 % (was +29 %).
- **The gain in bits per grant is steadier than the percentiles:** 229 bits for
  bundled TBoMS and the long PUSCH, 216 for bundled repetition, 211 for TBoMS
  without bundling and 194 for Rel-15 repetition.
- **TBoMS relies more on HARQ.** It loses more TBs for good than repetition with
  the same DM-RS: 2.8 % against 1.8 % with bundling, 4.1 % against 2.9 % without.

### Why TBoMS beats bundled repetition at the edge

At low code rates the two have the same link performance, so the 5th-percentile
difference (+26 %) needs another reason. `examples/tboms_link_adaptation.py`
gives the delivered bits per slot at a fixed SINR, with the simulator's own MCS
selection and HARQ, on 4 RBs (the typical grant):

| SINR | Rep x2, pos1, bundled | TBoMS x2, pos1, bundled |
| --- | --- | --- |
| -18 dB | 3.5 (MCS 0, 32 bits) | 0.2 (MCS 0, 64 bits) |
| -16 dB | 5.9 (MCS 0, 32 bits) | 6.6 (MCS 0, 64 bits) |
| -14 dB | 8.2 (MCS 0, 32 bits) | 11.6 (MCS 0, 64 bits) |
| -12 dB | 14.9 (MCS 0, 32 bits) | 16.4 (MCS 0, 64 bits) |
| -10 dB | 27.5 (MCS 2, 56 bits) | 29.8 (MCS 0, 64 bits) |
| -8 dB | 50.8 (MCS 5, 104 bits) | 53.5 (MCS 2, 112 bits) |
| -6 dB | 87.6 (MCS 7, 176 bits) | 83.8 (MCS 4, 168 bits) |
| -4 dB | 173.2 (MCS 10, 352 bits) | 173.5 (MCS 7, 352 bits) |

At -14 dB both schemes are at MCS 0. Repetition sends 32 bits per grant, while
TBoMS sends 64 bits and lets HARQ collect the energy, which delivers 40 % more.
Above about -10 dB the MCS adapts and the two are within 10 %. At -18 dB the
larger TB fails and repetition is better. A lower-rate MCS entry, TB scaling, or
a TB size chosen for HARQ would shift this balance, so read the edge gain as a
property of the MCS floor and the 10 % BLER rule rather than of TBoMS coding.

### Link abstraction check

The mutual-information abstraction was compared with the bit-true decoder for
the TBoMS schemes on 400 TBs per point (`results/tboms/l2s_validation.json`). At
3 km/h its error in the 10 % BLER point, averaged over the three payloads, is
-0.27 dB for TBoMS pos1 and -0.33 dB bundled (the abstraction is slightly
optimistic). The matching errors are -0.31 dB for Rel-15 repetition, -0.41 dB
for bundled repetition and -0.33 dB for the 4-DM-RS long PUSCH. Schemes with
pos1 or four DM-RS are therefore compared within about 0.1 dB. pos0 without
bundling has an error of -0.07 dB, so the system runs put it at a disadvantage
of about 0.2 dB; the pos0 bundled formats lose about 0.1 dB in the same way.

## Caveats

- DM-RS bundling and the long PUSCH both assume that the UE keeps phase
  continuity and constant power over the two slots.
- Two consecutive uplink slots with all 28 symbols are available. TBoMS also
  works over the non-consecutive uplink slots of a TDD pattern and next to SRS
  or PUCCH symbols. A 28-symbol PUSCH does not, and neither case is modelled here;
  [`results-tboms-errors.md`](results-tboms-errors.md) adds the SRS symbols.
- N = 2 slots only. TBoMS allows up to 8 slots, where the low-rate gain of
  bundling and the TB-size effect may both be larger.
- One code block per TB, ideal CRC, known channel statistics, QPSK.
- HARQ draws each transmission independently at the BLER of the accumulated
  buffer, which slightly favours schemes that lean on HARQ.
- The 5th percentile is 6-24 kbit/s and rests on about 135 UEs per scheme.
  Quote the intervals, not the point values.
- The slot-by-slot rate matching was checked against the text of TS 38.212
  V17.4.0. The TBS rule was checked against
  [TS 38.214 6.1.4.2](https://itecspec.com/3gpp/38.214/s/6.1.4.2) in a copy of
  V19.3.0, not in a Rel-17 edition: N_RE = N min(156, N'_RE) n_PRB for N slots.
  The formats here have at most 156 data REs per RB and slot, so the cap never
  acts and the sum over both slots is the same.

## Reproduce

```bash
pip install -e ".[lls,plot]"
python examples/tboms_lls.py curves          # 12 cases, ~30 min on 4 cores
python examples/tboms_lls.py paired          # 6 cases, ~25 min on 4 cores
python examples/long_pusch_sls.py --lls results/tboms --drops 20 \
    --cases mcs2_3kmh,mcs5_3kmh,mcs5_120kmh,mcs9_3kmh --out results/tboms/sls_mapping.json
python examples/long_pusch_l2s_validation.py --lls results/tboms --n-tb 400 \
    --out results/tboms/l2s_validation.json
python examples/tboms_system.py --jobs 4     # 11 schemes x 24 drops, ~2 h on 4 cores
python examples/tboms_link_adaptation.py --rb 4
python examples/tboms_plot.py --out docs     # tables and figures
```

For the two `tboms_lls.py` runs, set `NUMBA_NUM_THREADS=1` and start one process
per case (`--only`) to use all cores. The system runs use
`ULFullBufferConfig(cache_rays=True)`, which keeps the static terms of every ray
in memory and gives the same channel to single precision, several times faster
when the channel is refreshed every slot.

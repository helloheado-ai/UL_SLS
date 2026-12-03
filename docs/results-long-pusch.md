# Long PUSCH (28 symbols) vs PUSCH repetition over two slots

Study date 2026-12-03.  Question: for a power-limited cell-edge UE, does
one long PUSCH that spans two slots (28 symbols, one TB rate matched over
all of them at a low code rate) cover better than PUSCH repetition type A
over the same two slots?

## Bottom line

- Both two-slot schemes beat a one-slot PUSCH by 2.8-4.6 dB of MCL. Next to
  that, the long PUSCH's own gain is small.
- **Against Rel-15 repetition (RV 0/2, two DM-RS per slot, each slot
  estimated on its own), the best long PUSCH gains 0.15-0.3 dB at low
  payloads (per-slot code rate 0.19-0.37). It gains 0.4-0.65 dB at a
  per-slot rate of 0.66.**
- **Against repetition with Rel-17 DM-RS bundling, using the best DM-RS
  configuration for each, the gain is 0-0.25 dB.** Repetition with bundling
  and one DM-RS per slot gets almost all of the long PUSCH's benefit.
- The gain is not the "coding gain of a long codeword". NR LDPC is
  rate-compatible (raptor-like). Repetition with RV 0 then RV 2 sends
  different parity bits in each slot, so the combined codeword is already
  a low-rate incremental-redundancy code. With ideal channel estimation and
  the same DM-RS, long PUSCH and repetition are within 0.06 dB at code
  rates 0.19-0.37. Only at a per-slot rate of 0.66 does the gap that RV 2
  leaves in the circular buffer cost repetition 0.28 dB.
- What the long PUSCH buys is:
  1. Joint channel estimation over both slots: 0.15-0.25 dB. The same
     gain comes from DM-RS bundling.
  2. Fewer DM-RS symbols: 2-3 DM-RS over 28 symbols instead of 4. This
     gives more data REs, a lower code rate and more energy per
     information bit: 0.1-0.3 dB.
- Two DM-RS over 28 symbols are enough up to 30 km/h. At 120 km/h, three
  are best. One DM-RS loses 1.1-1.5 dB at 120 km/h.
- Repetition with chase combining (the same RV in both slots) loses
  0.5-0.6 dB at MCS 5 and 1.2-1.4 dB at MCS 9 compared with RV cycling.
  It loses nothing at MCS 2, where one slot already sends the whole
  mother codeword. A long PUSCH is 0.4-1.9 dB better than chase
  repetition.
- In the system-level mapping (UMa at full load, 10 PRB at 23 dBm), the
  long PUSCH puts 0.5-1.5 % more UEs in coverage than Rel-15 repetition.
  It adds 0-0.3 % over repetition with DM-RS bundling.

## Scenario

| Item | Value |
| --- | --- |
| UE | 1 Tx port at P_CMAX 23 dBm on 10 PRB, DFT-s-OFDM, QPSK |
| gNB | 4 Rx antennas, uncorrelated |
| Channel | TDL-C, 300 ns delay spread, 3.5 GHz, 30 kHz SCS. Doppler from the speed: 3 / 30 / 120 km/h = 10 / 97 / 389 Hz. The channel evolves continuously over both slots (nrdlsim sum-of-sinusoids TDL) |
| Payload | Fixed TBS, from a one-slot PUSCH (12 data symbols, 10 PRB) at MCS 2 / 5 / 9 of MCS table 1: TBS 552 / 1064 / 1928, per-slot code rate 0.19 / 0.37 / 0.66 |
| Coding | Bit-true NR LDPC: TS 38.212 base graphs (BG2 here, one code block), CRC, filler bits, circular-buffer rate matching with the RV starts k0 of Table 5.4.2.1-2, bit interleaver, layered sum-product decoder (25 iterations), CRC assumed ideal |
| DM-RS | Type 1, one port, no data in DM-RS symbols, +3 dB DM-RS EPRE |
| Channel estimation | 2-D LMMSE: frequency Wiener filter per DM-RS symbol, then time Wiener interpolation with Jakes correlation over the estimation window (statistics known). The estimation error variance enters the MMSE equaliser and the LLRs |
| Metric | SNR per receive antenna at 10 % BLER, at the same transmit power per RE for every scheme. A difference in required SNR is therefore a difference in MCL |
| Statistics | 1,000 TBs per SNR point. All schemes see the same channel and noise realisations (common random numbers), so differences of about 0.1 dB or less are within the noise |

Schemes (all in the same two slots on the same PRBs):

| Scheme | What it is |
| --- | --- |
| 1 slot, pos1 | Reference: the TB in one slot. DM-RS at symbols 2 and 11 |
| Rep x2, pos1 / pos0 | Rel-15 PUSCH repetition type A, K = 2, RV 0 then 2. DM-RS at 2 and 11 (pos1) or 2 (pos0) in each slot. Each slot's channel is estimated from its own DM-RS |
| Rep x2, ..., bundled | Same, with Rel-17 DM-RS bundling: the channel is estimated jointly over both slots |
| Rep x2, pos1, chase | Repetition with RV 0 in both slots (pure chase combining) |
| Long 28, N DM-RS | One 28-symbol PUSCH, rate matched once (RV 0) over all of its data REs, with joint channel estimation. 4 DM-RS at the repetition-pos1 positions {2, 11, 16, 25} (isolates coding and joint estimation from overhead); 3 at {4, 13, 23}; 2 at {6, 20}; 1 at {13} |

Resources at MCS 5 (TBS 1064, so 1080 bits including the CRC):

| Scheme | DM-RS symbols / 28 | coded bits | effective code rate |
| --- | --- | --- | --- |
| 1 slot, pos1 | 2 (in 14) | 2880 | 0.375 |
| Rep x2, pos1 (also bundled, chase) | 4 | 5760 | 0.188 |
| Rep x2, pos0 (also bundled) | 2 | 6240 | 0.173 |
| Long 28, 4 DM-RS | 4 | 5760 | 0.188 |
| Long 28, 3 DM-RS | 3 | 6000 | 0.180 |
| Long 28, 2 DM-RS | 2 | 6240 | 0.173 |
| Long 28, 1 DM-RS | 1 | 6480 | 0.167 |

The BG2 mother code has rate 0.2 (a 5,560-bit circular buffer at this TBS).
Every two-slot scheme therefore reaches the mother code, and RV 0 plus
RV 2 cover the whole buffer. That is why repetition with RV cycling
already behaves like one long codeword.

## Link-level results

![BLER vs SNR](long-pusch-bler.png)

Each cell gives the SNR at 10 % BLER in dB. In brackets is the gain over
Rel-15 repetition ("Rep x2, pos1"); positive means the scheme needs less
SNR.

MCS 2 (TBS 552, per-slot rate 0.19)

| Scheme | 3 km/h, ideal CE | 3 km/h | 30 km/h | 120 km/h |
| --- | --- | --- | --- | --- |
| 1 slot, pos1 | -7.87 (-3.25) | -7.07 (-2.75) | -7.03 (-2.83) | -6.94 (-3.18) |
| Rep x2, pos1 | -11.12 | -9.83 | -9.86 | -10.12 |
| Rep x2, pos0 | -11.53 (+0.41) | -9.65 (-0.18) | -9.73 (-0.13) | -9.36 (-0.76) |
| Rep x2, pos1, bundled | -11.07 (-0.05) | -10.09 (+0.26) | -10.05 (+0.19) | -10.27 (+0.15) |
| Rep x2, pos0, bundled | -11.42 (+0.30) | -10.10 (+0.27) | -10.14 (+0.28) | -10.00 (-0.12) |
| Rep x2, pos1, chase | -11.04 (-0.07) | -9.74 (-0.09) | -9.84 (-0.02) | -10.11 (-0.01) |
| Long 28, 4 DM-RS | -11.07 (-0.05) | -10.07 (+0.24) | -10.08 (+0.22) | -10.24 (+0.12) |
| Long 28, 3 DM-RS | -11.31 (+0.19) | -10.14 (+0.31) | -10.12 (+0.26) | -10.26 (+0.14) |
| Long 28, 2 DM-RS | -11.44 (+0.32) | -10.15 (+0.32) | -10.11 (+0.25) | -10.01 (-0.11) |
| Long 28, 1 DM-RS | -11.64 (+0.52) | -9.72 (-0.11) | -9.70 (-0.16) | -8.59 (-1.53) |

MCS 5 (TBS 1064, per-slot rate 0.37)

| Scheme | 3 km/h, ideal CE | 3 km/h | 30 km/h | 120 km/h |
| --- | --- | --- | --- | --- |
| 1 slot, pos1 | -4.28 (-3.79) | -3.95 (-3.53) | -3.97 (-3.49) | -3.88 (-3.78) |
| Rep x2, pos1 | -8.07 | -7.48 | -7.46 | -7.66 |
| Rep x2, pos0 | -8.41 (+0.34) | -7.37 (-0.11) | -7.31 (-0.15) | -6.99 (-0.67) |
| Rep x2, pos1, bundled | -8.09 (+0.02) | -7.63 (+0.15) | -7.59 (+0.13) | -7.80 (+0.14) |
| Rep x2, pos0, bundled | -8.40 (+0.33) | -7.74 (+0.26) | -7.62 (+0.16) | -7.58 (-0.07) |
| Rep x2, pos1, chase | -7.45 (-0.62) | -6.92 (-0.56) | -6.84 (-0.62) | -7.14 (-0.52) |
| Long 28, 4 DM-RS | -8.01 (-0.06) | -7.66 (+0.18) | -7.60 (+0.14) | -7.79 (+0.13) |
| Long 28, 3 DM-RS | -8.18 (+0.11) | -7.72 (+0.24) | -7.65 (+0.19) | -7.83 (+0.17) |
| Long 28, 2 DM-RS | -8.38 (+0.31) | -7.71 (+0.23) | -7.65 (+0.19) | -7.67 (+0.01) |
| Long 28, 1 DM-RS | -8.54 (+0.46) | -7.43 (-0.05) | -7.36 (-0.10) | -6.39 (-1.26) |

MCS 9 (TBS 1928, per-slot rate 0.66)

| Scheme | 3 km/h, ideal CE | 3 km/h | 30 km/h | 120 km/h |
| --- | --- | --- | --- | --- |
| 1 slot, pos1 | -0.20 (-4.54) | -0.11 (-4.31) | -0.05 (-4.30) | -0.02 (-4.59) |
| Rep x2, pos1 | -4.74 | -4.42 | -4.35 | -4.61 |
| Rep x2, pos0 | -5.26 (+0.52) | -4.57 (+0.15) | -4.51 (+0.16) | -4.04 (-0.57) |
| Rep x2, pos1, bundled | -4.79 (+0.05) | -4.57 (+0.16) | -4.54 (+0.19) | -4.75 (+0.14) |
| Rep x2, pos0, bundled | -5.25 (+0.51) | -4.92 (+0.50) | -4.74 (+0.39) | -4.74 (+0.13) |
| Rep x2, pos1, chase | -3.38 (-1.36) | -3.15 (-1.26) | -3.06 (-1.29) | -3.42 (-1.18) |
| Long 28, 4 DM-RS | -5.02 (+0.28) | -4.77 (+0.36) | -4.67 (+0.32) | -4.88 (+0.28) |
| Long 28, 3 DM-RS | -5.22 (+0.48) | -4.91 (+0.49) | -4.81 (+0.46) | -5.00 (+0.39) |
| Long 28, 2 DM-RS | -5.42 (+0.68) | -5.07 (+0.65) | -4.95 (+0.59) | -5.01 (+0.40) |
| Long 28, 1 DM-RS | -5.60 (+0.86) | -4.90 (+0.48) | -4.82 (+0.47) | -3.48 (-1.13) |

### Where the gain comes from (3 km/h)

The rows below compare schemes that differ in one respect at a time.

| Effect | Comparison | MCS 2 | MCS 5 | MCS 9 |
| --- | --- | --- | --- | --- |
| Coding: one long codeword vs RV 0 + RV 2 | Long 4 vs Rep pos1, ideal CE | -0.05 | -0.06 | +0.28 |
| Coding: incremental redundancy vs chase | Rep pos1 vs chase, ideal CE | +0.07 | +0.62 | +1.36 |
| Joint estimation over both slots | Rep pos1 bundled vs Rep pos1 | +0.26 | +0.15 | +0.16 |
| DM-RS 4 to 2 with joint estimation | Long 2 vs Long 4 | +0.08 | +0.05 | +0.30 |
| Long PUSCH vs best Rel-17 repetition | best Long vs best bundled Rep | +0.05 | -0.02 | +0.15 |

Reading:

- **Coding.** The NR LDPC extension parity bits each sit on their own check
  row. Sending parity columns 25 Zc onward (RV 2) instead of the ones that
  directly follow RV 0 therefore costs almost nothing while both slots
  together still fit in the mother code. At MCS 9 one slot sends 2,880 bits
  of a 10,400-bit buffer. RV 0 plus RV 2 leave a 2,320-bit gap of
  low-degree parity that a contiguous long codeword uses, and that costs
  repetition 0.28 dB.
- **Chase vs incremental redundancy.** The chase loss grows with the
  per-slot code rate (0.07 / 0.62 / 1.36 dB). That is the regime where a
  low-rate code beats repeating a high-rate one.
- **Channel estimation.** At 3-30 km/h, estimating over both slots
  (long PUSCH or bundled repetition) gains 0.15-0.25 dB over per-slot
  estimation. With joint estimation, thinning the DM-RS from 4 to 2 symbols
  costs nothing in estimation quality. It adds data REs instead (+0.05 to
  +0.3 dB).
- **Speed.** At 120 km/h the channel changes noticeably within 1 ms. Two
  DM-RS 14 symbols apart then interpolate worse, three DM-RS are best, and
  a single DM-RS fails (-1.1 to -1.5 dB). Per-slot estimation with one
  DM-RS (Rep pos0) loses 0.6-0.8 dB.
- **Repetition vs one slot.** Two slots gain 2.8-4.6 dB. That is more than
  the 3 dB of double energy, because the second slot also halves the code
  rate and adds time diversity.

## System-level mapping

`examples/long_pusch_sls.py` takes the UL large scale of the `system`
preset: UMa, 3.5 GHz, ISD 500 m, 20 drops, 11,400 UEs, at full load with
P0 -86 dBm and alpha 0.9 as in M1. It treats every UE as the cell-edge UE
under study, sending this TB at 23 dBm on 10 PRB. Its SINR per RE is its
coupling gain over the serving cell's noise plus mean full-load
interference. The LLS curve gives its BLER (interference treated as
Gaussian noise, the SLS port-0 SINR taken as the per-antenna SNR of the
4-Rx link). The full-load SINR is -19.7 / -14.4 / +5.0 dB at the 5th /
10th / 50th percentile. The noise-limited SNR is -6.5 / -1.1 / +18.0 dB.

Coverage is the share of UEs with BLER at or below 10 %. Edge throughput
is TBS x (1 - BLER) per ms, averaged over the 19 % of UEs whose full-load
SINR lies in [-12, -2] dB (the band where the schemes differ). MCL is
P_CMAX - (N_thermal(3.6 MHz) + NF 5 dB + SNR_10%).

| Case | Scheme | MCL (dB) | Coverage, full load | Coverage, noise limited | Edge throughput (kbit/s) |
| --- | --- | --- | --- | --- | --- |
| MCS 5, 3 km/h | 1 slot | 130.4 | 72.4 % | 93.0 % | 994 * |
| | Rep x2 pos1 | 133.9 | 79.9 % | 95.6 % | 839 |
| | Rep x2 pos1 chase | 133.4 | 78.7 % | 95.2 % | 779 |
| | Rep x2 pos0 bundled | 134.2 | 80.4 % | 95.8 % | 862 |
| | Long 28, 2 DM-RS | 134.1 | 80.4 % | 95.8 % | 861 |
| MCS 5, 120 km/h | Rep x2 pos1 | 134.1 | 80.3 % | 95.8 % | 843 |
| | Rep x2 pos1 bundled | 134.2 | 80.5 % | 95.9 % | 855 |
| | Long 28, 3 DM-RS | 134.3 | 80.6 % | 95.9 % | 856 |
| MCS 2, 3 km/h | Rep x2 pos1 | 136.3 | 83.9 % | 97.0 % | 523 |
| | Rep x2 pos0 bundled | 136.5 | 84.4 % | 97.2 % | 526 |
| | Long 28, 2 DM-RS | 136.6 | 84.6 % | 97.2 % | 530 |
| MCS 9, 3 km/h | 1 slot | 126.5 | 63.4 % | 88.7 % | 346 |
| | Rep x2 pos1 | 130.9 | 73.4 % | 93.5 % | 981 |
| | Rep x2 pos1 chase | 129.6 | 70.7 % | 92.2 % | 723 |
| | Rep x2 pos0 bundled | 131.4 | 74.6 % | 93.9 % | 1050 |
| | Long 28, 2 DM-RS | 131.5 | 74.9 % | 94.0 % | 1111 |

\* The one-slot PUSCH sends a new TB in each slot, so where it decodes, it
carries twice as much. In this band many UEs sit above its threshold, so
its edge throughput is higher at MCS 5. The two-slot schemes are for the
UEs below it.

The full table for every scheme and case is in
`results/long_pusch/sls_mapping.json`. At full load the IoT is about
13 dB, so the bottom 10 % of UEs (SINR below -14 dB) are out of coverage
with any two-slot scheme. Reaching them takes more slots or fewer PRBs,
not a different two-slot format.

## Caveats

- One code block per TB (TBS up to 3,824 bits at these rates). For larger
  TBs, a long PUSCH's segmentation into fewer, longer code blocks would
  add a small further gain that is not modelled here.
- Ideal CRC, no PAPR or MPR differences (both formats use the same
  waveform and modulation), no phase discontinuity between slots: bundled
  repetition and the long PUSCH assume the UE keeps phase continuity, as
  Rel-17 DM-RS bundling requires.
- The receiver knows the channel statistics (delay profile, Doppler). A
  mismatched or robust estimator would penalise sparse DM-RS more at high
  speed.
- The 1,000 TBs per point and common random numbers resolve differences of
  about 0.1 dB. The gains of 0.3 dB and above are significant; smaller ones
  are indicative.
- The long PUSCH's TBS follows the repetition reference. A long PUSCH that
  sizes its TBS from all 28 symbols at the same MCS would carry about twice
  the payload instead, which is a throughput trade, not a coverage one.

## Reproduce

```bash
pip install -e ".[lls,plot]"
python examples/long_pusch_lls.py --out results/long_pusch --n-tb 1000   # ~1.5 h on 4 cores
python examples/long_pusch_sls.py --drops 20                            # ~3 min
python examples/long_pusch_plot.py --out docs
```

Code: `ulsls/lls/nr_ldpc.py` (NR LDPC chain) and `ulsls/lls/long_pusch.py`
(schemes, channel, DM-RS estimation, DFT-s-OFDM detection, BLER loop).
Tests: `tests/test_lls_long_pusch.py`.

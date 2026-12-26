# Long PUSCH (28 symbols) vs PUSCH repetition over two slots

Study date 2026-12-03.  Question: for a power-limited cell-edge UE, does
one long PUSCH that spans two slots (28 symbols, one TB rate matched over
all of them at a low code rate) cover better than PUSCH repetition type A
over the same two slots?

Update 2026-12-24: [`results-tboms.md`](results-tboms.md) adds Rel-17 TBoMS to
this comparison and repeats the system-level runs with 24 drops. Use its
percentiles instead of the 8-drop ones below.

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
- **System level** (57-cell UMa, 1T4R, full buffer, real interference,
  link adaptation and HARQ; the 20 % of UEs whose grants predict a SINR
  below -3 dB use the coverage scheme):
  - Cell throughput and the median coverage-UE throughput do not change
    (within 0.5 % and 3 %).
  - Each two-slot grant of a coverage-mode UE carries 229-235 bits with
    the long PUSCH. That is 18-21 % more than Rel-15 repetition (194 bits)
    and 7-9 % more than repetition with DM-RS bundling (215 bits).
  - At the bottom of the coverage-UE distribution, the long PUSCH raises
    the 5th-percentile throughput by 56-64 % over Rel-15 repetition. DM-RS
    bundling raises it by 29 %. Those percentiles are 16-27 kbit/s, decided
    by a few dozen deep-edge UEs, so treat the size of the gain as
    indicative. The share of coverage UEs below 50 kbit/s falls from 11.3 %
    (repetition) to 9.4-9.5 % (long PUSCH) and 10.6 % (bundled).
  - Residual BLER after 4 HARQ transmissions: 4.4 % with one slot, 2.7 %
    with Rel-15 repetition, 1.9 % with bundled repetition, 2.4-2.7 % with
    the long PUSCH.
- In the earlier link-budget mapping (UMa at full load, 10 PRB at 23 dBm),
  the long PUSCH puts 0.5-1.5 % more UEs in coverage than Rel-15
  repetition, and 0-0.3 % more than repetition with DM-RS bundling.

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
  together still fill the whole circular buffer. At MCS 9 one slot sends
  2,880 bits of a 10,400-bit buffer. RV 0 plus RV 2 leave a 2,320-bit gap of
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

## System-level simulation

The link curves above fix the SNR. In a system, a coverage scheme also
changes what the scheduler, link adaptation and HARQ do, and how much
interference the cell-edge UEs see and cause. This section runs the
schemes inside the UL_SLS slot loop.

### Set-up

| Item | Value |
| --- | --- |
| Layout | UMa (TR 38.901): 19 sites x 3 cells, ISD 500 m, wrap-around, 80 % indoor (20 % high-loss O2I), 10 UEs per cell |
| Carrier | 3.5 GHz, 20 MHz at 30 kHz (51 PRB), RBG of 4 PRB |
| gNB | 4 receive ports: 2 columns x 2 polarisations of 8-element vertical sub-arrays, MMSE-IRC against the UEs actually scheduled in the 8 strongest other cells (white interference beyond them) |
| UE | 1 transmit port, P_CMAX 23 dBm, open-loop PC (P0 -86 dBm, alpha 0.9), 3 km/h |
| Channel | TR 38.901 3-D clustered channel, fast fading re-drawn **every slot** (so the two slots see different channels and different interference) |
| Traffic, scheduler | Full buffer, power-aware PF over RBGs, SRS every 10 slots (ideal) |
| Coverage mode | A UE whose grant predicts a wideband SINR below -3 dB sends with the scheme under test; the others use the normal one-slot PUSCH. That is about 20 % of UEs. The grant keeps its RBGs for the scheme's two slots |
| Coverage link adaptation | QPSK, MCS table 3 (R = 30/1024 to 602/1024), largest TBS with predicted BLER at most 10 %, its own OLLA loop. TBS from one slot for repetition, from all 28 symbols for the long PUSCH (as for TB processing over multiple slots) |
| HARQ | Up to 4 transmissions, 8-slot RTT. A retransmission repeats the whole scheme with the next RVs and adds to the same buffer |
| Runs | 8 drops x 400 slots (60 warm-up) per scheme, the same drops and random streams for every scheme. The other 3 schemes ran on the first 4 drops (`results/long_pusch/system/`) |

### Link-to-system abstraction

Each coverage-mode transmission is decoded with a mutual-information-per-bit
(MIB) abstraction that follows the LDPC circular buffer exactly
(`ulsls/lls/l2s.py`, `ulsls/engine/coverage.py`):

1. Per slot, the engine gives the post-IRC SINR of each frequency point.
   The DM-RS estimation error variance of each data symbol (the same LMMSE
   filters as the link simulator, at the UE's speed and SNR) degrades it.
   DFT-s-OFDM equalisation then gives one SINR per data symbol.
2. The symbol's bits go to their circular-buffer positions under the TS
   38.212 rate matching of the scheme's RVs. A bit sent twice adds its
   SINRs (chase combining); a new bit adds new information (incremental
   redundancy).
3. The decoding metric is the mutual information collected per payload
   bit, sum J(SINR_bit) / K'. It maps to BLER through curves calibrated on
   the bit-true decoder under AWGN for 6 block sizes x 8 code rates
   (`ulsls/lls/data/l2s_calibration.json`).

Validated on the same channel realisations as the bit-true link simulator
(`results/long_pusch/l2s_validation*.json`):

- With ideal channel estimation the abstraction is within 0.1 dB of the
  decoder for every scheme, chase combining included.
- With DM-RS estimation, the analytic error variance alone leaves the
  abstraction 0.5 dB optimistic. Scaling it by 1.75 (fitted) removes the
  mean bias, leaving a spread of about 0.25 dB across schemes, speeds and
  rates. That spread includes about 0.2 dB in the long PUSCH's disfavour
  at MCS 9 and about 0.5 dB too much penalty for chase repetition at
  MCS 9.

### Results

UE throughput in kbit/s. Changes are relative to Rel-15 repetition.
"Coverage UEs" are the UEs that used coverage mode, the same 20 % in every
run.

| Scheme | Cell throughput (Mbit/s) | All UEs 5th pct | Coverage UEs 5th pct | 10th pct | median | bits per grant | first-tx BLER | residual BLER |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 slot, pos1 | 47.76 | 250 (-2 %) | 17 (+6 %) | 43 (+21 %) | 771 (-2 %) | 96 per slot | 0.247 | 0.044 |
| Rep x2, pos1 | 47.75 | 253 | 16 | 36 | 788 | 194 | 0.193 | 0.027 |
| Rep x2, pos1, bundled | 47.93 | 287 (+13 %) | 21 (+29 %) | 45 (+25 %) | 782 (-1 %) | 215 | 0.179 | 0.019 |
| Long 28, 4 DM-RS | 47.98 | 281 (+11 %) | 27 (+64 %) | 52 (+47 %) | 790 (+0 %) | 229 | 0.211 | 0.024 |
| Long 28, 3 DM-RS | 47.95 | 286 (+13 %) | 25 (+56 %) | 52 (+47 %) | 762 (-3 %) | 235 | 0.214 | 0.027 |

A paired bootstrap over the 8 drops gives these 90 % intervals for the
change in the coverage-UE 5th percentile against Rel-15 repetition:
bundled +13 to +33 %, long 4 DM-RS +44 to +69 %, long 3 DM-RS +33 to +64 %,
one slot -24 to +18 %. For the median, every interval spans zero
(about -8 to +3 %).

Share of coverage UEs below a throughput:

| Scheme | < 1 kbit/s | < 10 kbit/s | < 50 kbit/s | mean (kbit/s) |
| --- | --- | --- | --- | --- |
| 1 slot, pos1 | 2.1 % | 3.9 % | 11.3 % | 963 |
| Rep x2, pos1 | 1.9 % | 3.4 % | 11.3 % | 964 |
| Rep x2, pos1, bundled | 1.2 % | 2.7 % | 10.6 % | 974 |
| Long 28, 4 DM-RS | 1.5 % | 2.8 % | 9.5 % | 968 |
| Long 28, 3 DM-RS | 1.6 % | 2.8 % | 9.4 % | 969 |

![Coverage-UE throughput CDF](long-pusch-system-cdf.png)

The left panel is the whole CDF of the coverage-mode UEs. The schemes
overlap above about the 20th percentile, because most coverage UEs are
not limited by the PUSCH format, which matches the unchanged median and
cell throughput. The right panel zooms on the lowest 20 % on a log axis,
where the formats differ. Each curve starts at its share of UEs below
1 kbit/s (1.2-2.1 %, mostly UEs with no TB decoded in the window).

The 4-drop runs of the other schemes (`results/long_pusch/system/`)
fall in the same pattern:

- Chase repetition is level with Rel-15 repetition (-2 to -3 %).
- Repetition with one DM-RS per slot and bundling gains 4-15 %.
- The long PUSCH with 2 DM-RS gains 34-42 % at the 5th and 10th
  percentiles, but has the highest residual BLER of the long formats
  (3.2 %).

Reading:

- **Nothing changes for the system as a whole.** Cell throughput moves by
  less than 0.5 % and the median coverage UE by at most 3 %. The schemes
  differ only in how efficiently the 20 % of edge UEs turn their two slots
  into bits, and those UEs hold few resources.
- **The long PUSCH carries more bits per grant at the same reliability.**
  It sends 229-235 bits per two-slot grant against 194 for Rel-15
  repetition and 215 for bundled repetition. That matches the link level:
  joint estimation and less DM-RS overhead account for most of it, and
  bundled repetition gets about half.
- **The gain shows up at the bottom of the distribution.** The worst-off
  edge UEs are where a fraction of a dB moves a UE from one MCS step to
  the next, or from failing to succeeding. Fewer coverage UEs fall below
  50 kbit/s: 9.4-9.5 % with the long PUSCH against 11.3 % with repetition.
- **Two slots against one.** One slot with HARQ delivers almost the same
  bits per slot (96 against 194 per two slots). The two-slot schemes cut
  its residual BLER from 4.4 % to 1.9-2.7 % and its outage (below
  10 kbit/s) from 3.9 % to 2.7-3.4 %. That is the coverage benefit of
  using two slots at all.
- **The size of the tail gain is uncertain.** The coverage-UE 5th
  percentile is only 16-27 kbit/s. It is set by a few dozen UEs at the
  MCS floor and depends on how link adaptation treats them. An earlier
  run with MCS table 1, whose lowest rate is 120/1024, made the long
  PUSCH's smallest TB twice repetition's. There, the long PUSCH's 5th
  percentile came out lower than repetition's
  (`results/long_pusch/system_mcs_table1/`). Read the direction as robust
  (the link level, bits per grant and the outage shares all agree) and the
  +56-64 % as indicative.

## Link-budget mapping onto the SLS geometry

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
  (The system-level run does size the long PUSCH's TBS from all 26 data
  symbols, with link adaptation choosing the MCS.)
- System level: full-buffer traffic only, 400 slots per drop and 8 drops.
  The tail percentiles of the coverage UEs rest on a few hundred UEs, so
  the bootstrap intervals, not the point values, are the result to quote.
- System level: the link abstraction's channel-estimation error scale
  (1.75) is fitted against the link simulator, which leaves about 0.25 dB
  of spread per scheme. SRS-based scheduling uses ideal SRS, and the
  -3 dB switch into coverage mode is a fixed threshold, not optimised per
  scheme.

## Reproduce

```bash
pip install -e ".[lls,plot]"
python examples/long_pusch_lls.py --out results/long_pusch --n-tb 1000   # ~1.5 h on 4 cores
python examples/long_pusch_sls.py --drops 20                            # ~3 min
python examples/long_pusch_plot.py --out docs
# system level
python examples/long_pusch_l2s_validation.py --n-tb 300                 # ~20 min
python examples/long_pusch_system.py --drops 4 --jobs 4 --slots 400     # ~14 min per scheme
python examples/long_pusch_system.py --drops 4 --jobs 4 --slots 400 --seed 2 \
    --out results/long_pusch/system_seed2 --schemes "1 slot, pos1;Rep x2, pos1;Rep x2, pos1, bundled;Long 28, 4 DM-RS;Long 28, 3 DM-RS"
python examples/long_pusch_system_plot.py --dir results/long_pusch/system results/long_pusch/system_seed2
```

Code: `ulsls/lls/nr_ldpc.py` (NR LDPC chain) and `ulsls/lls/long_pusch.py`
(schemes, channel, DM-RS estimation, DFT-s-OFDM detection, BLER loop);
`ulsls/lls/l2s.py` (MIB link-to-system abstraction and its AWGN calibration)
and `ulsls/engine/coverage.py` (coverage-mode link: TBS, MCS selection,
HARQ buffer), enabled in the full-buffer engine by
`ULFullBufferConfig(coverage_scheme=..., coverage_sinr_db=-3.0)`.
Tests: `tests/test_lls_long_pusch.py`.

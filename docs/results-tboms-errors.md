# Do the TBoMS and long-PUSCH coverage gains survive estimation errors?

Study date 2026-12-25. [`results-tboms.md`](results-tboms.md) found that TBoMS with
DM-RS bundling and a 28-symbol long PUSCH raise the 5th-percentile throughput of
cell-edge UEs by 60 to 66 % over Rel-15 repetition. Those runs had an exact
pathloss estimate at the UE and an ideal receiver for the UEs outside coverage
mode. This study repeats them with the error models of
[`results-m7-realistic-pc.md`](results-m7-realistic-pc.md).

## Bottom line

- **Yes, the gains hold.** 5th-percentile throughput of the cell-edge UEs against
  Rel-15 repetition, 24 drops, 90 % intervals:

  | Scheme | No errors | 3 dB pathloss error + DM-RS estimates | 6 dB + DM-RS estimates |
  | --- | --- | --- | --- |
  | TBoMS, bundled | +66 % (+45 to +70) | +47 % (+42 to +62) | +56 % (+46 to +67) |
  | Long PUSCH, 4 DM-RS | +60 % (+48 to +71) | +49 % (+43 to +63) | +60 % (+46 to +64) |
  | Repetition, bundled | +31 % (+18 to +40) | +21 % (+16 to +29) | +24 % (+15 to +33) |
  | TBoMS, not bundled | +11 % (-6 to +23) | +4 % (-10 to +26) | +22 % (-2 to +29) |

- Every point estimate is lower with the 3 dB error, but none of these changes is
  resolved: all their 90 % intervals contain zero, and the 6 dB error does not
  lower the gains further. Quote the gain as about 45 to 65 %.
- **Bundled TBoMS and the long PUSCH stay equal** (the long PUSCH is 1.5 % and 2.3 % ahead,
  both intervals contain zero), and both stay ahead of bundled repetition by 21 to 29 %.
- **The errors hardly reach the cell-edge UEs.** These UEs send at maximum power,
  so a wrong pathloss does not change their power, and their link model already had
  the channel estimation error. The errors cost the cell 3 % (3 dB) and 6 % (6 dB)
  of its throughput, the same for every scheme.
- **Channel estimation error is not counted twice.** The engine leaves it out for
  coverage-mode UEs, and a test now guards this. The interference covariance estimate
  was missing for them and has been added; it costs them about 0.2 dB.
- **It also holds with an estimated SRS, if the SRS is set up for the cell edge.** The
  runs above find the edge UEs on an ideal SRS. With an estimated one, 24 drops:

  | SRS and gNB estimate | 5th pct gain of bundled TBoMS | coverage-mode grants against ideal |
  | --- | --- | --- |
  | ideal | +53 % (+43 to +64) | 100 % |
  | one symbol over the whole band, raw estimate (the simulator's old model) | none, 5th pct is 0 | 5 % |
  | 4 symbols hopping over 4-RB parts (Rel-15), noise-aware estimate | +60 % (+51 to +69) | 94 % |

  So the loss of the gain with a noisy SRS came from the modelled SRS, not from a limit of
  edge UEs. Details are [below](#with-an-estimated-srs).

## Is the channel estimation error counted twice?

There are two models of the same error in the code:

| Model | Applies to | Content |
| --- | --- | --- |
| Link abstraction of coverage mode (`engine/coverage.py`) | coverage-mode TBs, always on | Wiener-filter error of the scheme's own DM-RS pattern, per slot or bundled, scaled to match the bit-true decoder |
| DM-RS receiver model (`phy/dmrs.py`) | off by default, `dmrs_estimation="lmmse"` | noise averaged over 2 RBs and one slot, the same for every scheme |

Loss of a one-layer TB on 4 RBs and 4 antennas at 3 km/h, in dB:

| SINR (dB) | coverage abstraction, Rel-15 repetition | coverage abstraction, bundled | DM-RS receiver model | covariance estimate |
| --- | --- | --- | --- | --- |
| -14 | 2.8 | 1.4 | 4.3 | 0.2 |
| -10 | 2.1 | 1.0 | 2.4 | 0.2 |
| -6 | 1.4 | 0.7 | 1.2 | 0.2 |
| -3 | 1.0 | 0.5 | 0.6 | 0.2 |

Applying both would take up to about 4 dB too much from the edge UEs, and would hide the
benefit of DM-RS bundling, because the second model does not know the scheme. The
branch with the receiver model already skipped coverage-mode TBs. With every UE in
coverage mode, switching the model on changes no result
(`tests/test_coverage_errors.py`).

The skip went one step too far: it also dropped the estimated interference
covariance, which the abstraction does not contain, because it was fitted to a link
simulator with known noise. Coverage-mode TBs now get it, per slot and RBG, from the
DM-RS symbols that the scheme has in that slot (two in every scheme compared here,
so it treats them alike).

"No errors" below therefore means: exact pathloss, ideal receiver for the normal
UEs, and channel estimation error for the coverage-mode UEs, as in
`results-tboms.md`.

## Set-up

As in [`results-tboms.md`](results-tboms.md): 57-cell UMa, 3.5 GHz, 20 MHz, 1T4R,
full buffer, 400 slots (60 warm-up), open-loop power control with P0 -86 dBm and
alpha 0.9, the same 24 drops. Five of its eleven schemes, all with two DM-RS per slot
(four in the long PUSCH). The errors:

- **UE pathloss estimate:** a constant N(0, std^2) per UE, std 3 or 6 dB. Both values
  are assumptions, see `results-m7-realistic-pc.md`.
- **DM-RS:** channel estimate for the normal UEs, interference covariance estimate
  for all UEs.

The errors draw from their own random streams, so all settings share the drops and
the fading. The runs without errors are those of `results-tboms.md`. Four of them,
repeated with the combined code, match UE by UE.

## Results

| Setting | Scheme | UEs in coverage mode | 5th pct (kbit/s) | 10th pct | median | below 50 kbit/s | bits per grant | residual BLER | cell (Mbit/s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| no errors | Rep x2, pos1 | 19.8 % | 14.6 | 35.0 | 784 | 11.6 % | 194 | 0.0290 | 48.21 |
| no errors | Rep x2, pos1, bundled | 19.8 % | 19.2 | 48.7 | 787 | 10.1 % | 216 | 0.0183 | 48.33 |
| no errors | TBoMS x2, pos1 | 19.7 % | 16.2 | 46.6 | 777 | 10.6 % | 211 | 0.0411 | 48.28 |
| no errors | TBoMS x2, pos1, bundled | 19.8 % | 24.1 | 52.8 | 775 | 9.6 % | 229 | 0.0276 | 48.37 |
| no errors | Long 28, 4 DM-RS | 19.8 % | 23.3 | 52.4 | 774 | 9.6 % | 229 | 0.0271 | 48.37 |
| 3 dB + DM-RS | Rep x2, pos1 | 20.8 % | 15.9 | 39.1 | 793 | 11.3 % | 189 | 0.0301 | 46.73 |
| 3 dB + DM-RS | Rep x2, pos1, bundled | 20.7 % | 19.2 | 47.5 | 780 | 10.2 % | 211 | 0.0197 | 46.81 |
| 3 dB + DM-RS | TBoMS x2, pos1 | 20.8 % | 16.6 | 48.5 | 781 | 10.4 % | 203 | 0.0425 | 46.79 |
| 3 dB + DM-RS | TBoMS x2, pos1, bundled | 20.8 % | 23.3 | 56.5 | 772 | 9.2 % | 226 | 0.0284 | 46.86 |
| 3 dB + DM-RS | Long 28, 4 DM-RS | 20.8 % | 23.7 | 56.4 | 778 | 9.2 % | 225 | 0.0283 | 46.89 |
| 6 dB + DM-RS | Rep x2, pos1 | 22.5 % | 17.1 | 44.1 | 871 | 10.4 % | 194 | 0.0302 | 45.29 |
| 6 dB + DM-RS | Rep x2, pos1, bundled | 22.5 % | 21.2 | 60.6 | 868 | 9.5 % | 214 | 0.0196 | 45.42 |
| 6 dB + DM-RS | TBoMS x2, pos1 | 22.5 % | 20.8 | 53.1 | 858 | 9.6 % | 206 | 0.0425 | 45.33 |
| 6 dB + DM-RS | TBoMS x2, pos1, bundled | 22.5 % | 26.7 | 60.7 | 863 | 8.6 % | 229 | 0.0283 | 45.48 |
| 6 dB + DM-RS | Long 28, 4 DM-RS | 22.5 % | 27.4 | 60.0 | 867 | 8.7 % | 230 | 0.0280 | 45.52 |

Percentiles, median and outage are over the UEs that used coverage mode in that run.
They rise with the errors because that set changes, not because edge UEs get faster.
With Rel-15 repetition, 330 UEs enter coverage mode and 186 leave it at 3 dB, and 591
enter and 221 leave at 6 dB. The newcomers are better placed: their median throughput is
2.0 Mbit/s against 0.7 for the original set, and in the four drops checked their median
coupling loss is 120 to 122 dB against 129 dB. At 6 dB, 64 % of them underestimate their
pathloss and so send too little power. Compare schemes within a setting, not settings with
each other.

![Gains with and without errors](tboms-errors-gain.png)

### The same UEs in every setting

To remove that effect, the next table follows the 2,705 UEs that were in coverage
mode without errors. Change in %, outage in percentage points, with 90 % intervals of
a bootstrap over the drops, paired over schemes and settings:

| KPI | Comparison | no errors | 3 dB + DM-RS | 6 dB + DM-RS |
| --- | --- | --- | --- | --- |
| 5th pct | TBoMS bundled vs Rel-15 repetition | +66 (+46 to +70) | +53 (+43 to +64) | +54 (+45 to +69) |
| 5th pct | Long PUSCH vs Rel-15 repetition | +60 (+48 to +71) | +54 (+44 to +64) | +53 (+45 to +66) |
| 5th pct | TBoMS bundled vs repetition bundled | +26 (+8 to +33) | +25 (+18 to +30) | +18 (+9 to +33) |
| 10th pct | TBoMS bundled vs Rel-15 repetition | +51 (+31 to +62) | +58 (+34 to +63) | +53 (+38 to +61) |
| 10th pct | Long PUSCH vs Rel-15 repetition | +50 (+32 to +62) | +57 (+35 to +62) | +51 (+36 to +58) |
| 10th pct | TBoMS bundled vs repetition bundled | +9 (-3 to +27) | +21 (+1 to +34) | +17 (+3 to +34) |
| below 50 kbit/s | TBoMS bundled vs Rel-15 repetition | -2.0 (-2.6 to -1.5) | -2.3 (-2.9 to -1.8) | -2.1 (-2.7 to -1.5) |
| below 50 kbit/s | Long PUSCH vs Rel-15 repetition | -2.0 (-2.6 to -1.5) | -2.3 (-2.9 to -1.8) | -2.0 (-2.6 to -1.3) |
| below 50 kbit/s | TBoMS bundled vs repetition bundled | -0.5 (-0.9 to -0.1) | -1.0 (-1.4 to -0.7) | -1.0 (-1.4 to -0.7) |

- The 5th-percentile gain over Rel-15 repetition changes by -13 points (-21 to +14)
  at 3 dB and -12 points (-17 to +17) at 6 dB for bundled TBoMS, and by -6 (-19 to +8)
  and -7 (-19 to +11) for the long PUSCH. The 10th percentile moves the other way by 1
  to 7 points. Neither is distinguishable from no change.
- Against bundled repetition, the outage advantage of bundled TBoMS grows from 0.5 to
  1.0 points; the change of -0.5 points (-1.0 to -0.1) is the only one in this table
  whose interval excludes zero.
- For one scheme, the errors cost the median of these UEs 6 to 10 % and the 5th
  percentile between -7.4 and +2.5 %, with intervals that contain zero.

## Why the errors matter so little here

Transmit power on 4 RBs, the typical coverage-mode grant (8 drops):

| Pathloss error (dB) | UEs | at P_CMAX | mean power (dBm) | more than 1 dB below the error-free power |
| --- | --- | --- | --- | --- |
| 0 | coverage mode | 100.0 % | 23.0 | 0.0 % |
| 0 | others | 35.6 % | 15.1 | 0.0 % |
| 3 | coverage mode | 99.8 % | 23.0 | 0.0 % |
| 3 | others | 35.9 % | 15.0 | 23.7 % |
| 6 | coverage mode | 98.6 % | 22.9 | 1.2 % |
| 6 | others | 35.1 % | 14.7 | 32.1 % |

- **Pathloss error.** An edge UE wants far more than 23 dBm, so an error of a few dB
  leaves it at 23 dBm. It only feels the error through the other UEs' interference.
- **Channel estimation error.** It was in the coverage results from the start, with
  the difference between bundled and unbundled DM-RS.
- **Covariance error.** About 0.2 dB, equal for all five schemes. It would be larger for
  formats with one DM-RS per slot, which were not repeated.
- **The gain itself** comes mostly from the doubled transport block at the lowest MCS
  (`results-tboms.md`), which none of these errors touches.

A closed loop on received power was not run. It removes the pathloss error and so
leads back to the first column.

## With an estimated SRS

All runs above use an ideal SRS, as the earlier coverage studies did. The gNB needs the
SRS to see that a UE is below -3 dB and to choose its RBGs and MCS. Switching on the
simulator's least-squares SRS made the coverage scheme disappear, so this section asks
whether that is a limit of edge UEs or of the model.

### What went wrong

The simulator had a single SRS model: one symbol over all 51 RBs, and each occasion used on
its own, without weighing it against its noise. A power-limited UE spreads 23 dBm over the
whole band, so the noise that remains looks like signal. Reading of one RBG for a UE at
P_CMAX with a 4-RB grant, median (and share above the -3 dB threshold):

| true SINR (dB) | whole band, raw | 4-RB hops, raw | whole band, noise-aware | 4-RB hops, noise-aware |
| --- | --- | --- | --- | --- |
| -14 | -6.4 (29 %) | -13.4 (0 %) | -13.1 (0 %) | -14.0 (0 %) |
| -10 | -5.8 (32 %) | -10.4 (0 %) | -10.0 (0 %) | -10.1 (0 %) |
| -6 | -4.6 (39 %) | -6.6 (8 %) | -6.0 (0 %) | -6.2 (0 %) |
| -3 | -3.1 (49 %) | -3.5 (42 %) | -3.0 (45 %) | -3.3 (43 %) |

The scheduler then picks the RBGs with the largest overestimates, which makes it worse.
Two independent remedies, both now in the simulator:

- **A standard SRS for the cell edge** (`srs_hop_rb`, `srs_symbols`, `srs_repetition`). NR
  lets a UE sound a part of the band at a time and hop, with up to four symbols per slot
  in Rel-15 (TS 38.211 6.4.1.4). Here: 4 symbols every 10 slots, each on another 4-RB
  part, so the band is covered in about 3 occasions (16 ms). A UE at P_CMAX gets
  11 dB more power per RE. 4 RBs is the smallest SRS bandwidth, for example C_SRS = 13 with
  48, 24, 12 and 4 RBs.
- **A noise-aware estimate** (`srs_estimation="lmmse"`, `engine/srs.py`). The gNB tracks the
  UE's mean received power over occasions and weights each estimate against its noise.
  This is gNB implementation, not specification.

### Result

3 dB pathloss error and DM-RS estimates as above, 24 drops, the same 2,705 UEs:

| SRS | Scheme | coverage-mode grants | first-tx BLER | 5th pct (kbit/s) | 10th pct | median | below 50 kbit/s | cell (Mbit/s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ideal | Rel-15 repetition | 109,022 | 0.200 | 14.9 | 33.4 | 732 | 11.9 % | 46.73 |
| ideal | TBoMS, bundled | 106,050 | 0.211 | 22.8 | 52.7 | 726 | 9.6 % | 46.86 |
| whole band, raw | Rel-15 repetition | 5,546 | 0.672 | 0.0 | 6.0 | 515 | 16.7 % | 37.76 |
| whole band, raw | TBoMS, bundled | 5,028 | 0.734 | 0.0 | 6.7 | 514 | 16.6 % | 37.77 |
| whole band, noise-aware | Rel-15 repetition | 34,170 | 0.221 | 6.3 | 44.6 | 539 | 10.6 % | 43.28 |
| whole band, noise-aware | TBoMS, bundled | 33,456 | 0.233 | 7.7 | 50.0 | 543 | 10.0 % | 43.32 |
| 4 hopping symbols, raw | Rel-15 repetition | 78,283 | 0.320 | 4.9 | 29.3 | 579 | 13.9 % | 42.44 |
| 4 hopping symbols, raw | TBoMS, bundled | 73,127 | 0.353 | 5.2 | 38.6 | 580 | 11.4 % | 42.80 |
| 4 hopping symbols, noise-aware | Rel-15 repetition | 103,785 | 0.214 | 14.0 | 28.4 | 607 | 13.3 % | 44.70 |
| 4 hopping symbols, noise-aware | TBoMS, bundled | 99,282 | 0.238 | 22.3 | 45.9 | 613 | 10.8 % | 44.82 |

Gain of bundled TBoMS over Rel-15 repetition:

| SRS | 5th pct (%) | 10th pct (%) | below 50 kbit/s (points) |
| --- | --- | --- | --- |
| ideal | +53 (+43 to +64) | +58 (+34 to +63) | -2.3 (-2.9 to -1.8) |
| whole band, raw | undefined, both are 0 | +10 (-3 to +29) | -0.1 (-0.4 to +0.2) |
| whole band, noise-aware | +23 (-1 to +57) | +12 (+5 to +21) | -0.6 (-1.0 to -0.2) |
| 4 hopping symbols, raw | +7 (-2 to +51) | +32 (+26 to +40) | -2.6 (-3.0 to -2.1) |
| 4 hopping symbols, noise-aware | +60 (+51 to +69) | +62 (+53 to +67) | -2.6 (-3.0 to -2.1) |

![Gain by SRS set-up](tboms-srs-gain.png)

- **With both changes the gain is all there**, for every scheme of the study: long PUSCH +61 %
  (+50 to +70), bundled repetition +30 % (+22 to +37), TBoMS without bundling +16 % (+1 to
  +26) at the 5th percentile. Bundled TBoMS and the long PUSCH stay equal (0.7 %, interval
  contains zero) and 23 to 24 % ahead of bundled repetition.
- **The standard SRS alone brings back the outage gain, but not the 5th percentile.** The edge
  UEs are found again (about 70 % of the ideal number of grants), but the 5th percentile
  stays at 5 kbit/s for both schemes, probably because raw estimates still mislead the
  deepest UEs.
- **The noise-aware estimate alone is not enough either.** The gNB no longer mistakes noise
  for signal, but coverage-mode grants stay at a third of the ideal number.
- **What an estimated SRS still costs:** 4 % of cell throughput and 16 to 17 % of the median of
  these UEs against an ideal SRS, the same for both schemes.

Six set-ups were first tried on 4 drops. Four symbols repeated over the whole band also
worked with the noise-aware estimate, so hopping is not the only option. Four symbols
repeated on the same part (one part per occasion, 65 ms for the band) lost about 7 % of cell
throughput against one part per symbol, because the estimates grow old.

### Limits of the SRS model

- **SRS symbols are not taken from the PUSCH.** Four symbols every 10 slots are 2.9 % of the
  uplink symbols, against 0.7 % for one, if all PUSCH stays clear of them.
- **A 28-symbol PUSCH cannot share a slot pair with an SRS**, and a TBoMS slot would have to be
  shortened. The model lets both overlap, which favours the long PUSCH more.
- All UEs use the same SRS set-up. A real gNB would keep a wideband SRS for UEs near the site.
- The hops follow a simple spread order, not the formula of the specification, and the last
  part covers the 3 RBs that the 48-RB configuration leaves out.
- The coverage decision still uses the SRS only, not HARQ feedback or PUSCH measurements.

## Caveats

- The caveats of `results-tboms.md` still apply: 5th percentiles of 15 to 27 kbit/s from
  about 135 UEs per scheme, two slots only, and phase continuity over both slots.
- 24 drops resolve a gain of 50 %, but not a change of that gain by 10 to 20 points.
- The SRS runs use the 3 dB pathloss error only.
- The pathloss error is constant in time, and 3 and 6 dB are not spec values.
- The covariance estimate uses each RBG and slot on its own, a pessimistic receiver.

## Reproduce

```bash
S='Rep x2, pos1;Rep x2, pos1, bundled;TBoMS x2, pos1;TBoMS x2, pos1, bundled;Long 28, 4 DM-RS'
E="--dmrs lmmse --dmrs-cov sample"
# ~50-60 min each on 4 cores; an interrupted run goes on where it stopped
python examples/tboms_system.py --schemes "$S" --pl-error 3 $E --work /tmp/err3 --out results/tboms/system_err3
python examples/tboms_system.py --schemes "$S" --pl-error 6 $E --work /tmp/err6 --out results/tboms/system_err6
# estimated SRS; the other three set-ups ran the first and fourth scheme only
H="--srs-symbols 4 --srs-hop-rb 4 --srs-repetition 1"
python examples/tboms_system.py --schemes "$S" --pl-error 3 $E --srs lmmse $H \
    --work /tmp/srs1 --out results/tboms/system_srs_hop_lmmse
S2='Rep x2, pos1;TBoMS x2, pos1, bundled'
python examples/tboms_system.py --schemes "$S2" --pl-error 3 $E --srs ls $H \
    --work /tmp/srs2 --out results/tboms/system_srs_hop_ls
python examples/tboms_system.py --schemes "$S2" --pl-error 3 $E --srs lmmse \
    --work /tmp/srs3 --out results/tboms/system_srs_lmmse
python examples/tboms_system.py --schemes "$S2" --pl-error 3 $E --srs ls \
    --work /tmp/srs4 --out results/tboms/system_srs_ls
python examples/tboms_errors.py --out docs          # tables and figure
python examples/tboms_errors.py --srs --out docs    # the same for the SRS set-ups
python examples/tboms_errors.py --model             # UE power, receiver and SRS errors
```

# M1 results: uplink power control and large-scale geometry

Run: `python examples/ul_geometry.py --drops 20 --jobs 4 --plot docs/m1-geometry.png`
(20 drops x 57 cells x 10 UEs = 11,400 UEs per row, seed 1, 2026-12-02).

## Model

- PUSCH power: TS 38.213 7.1.1 open loop,
  P = min(P_CMAX, P0 + 10 log10(2^mu M_RB) + alpha PL), P_CMAX = 23 dBm,
  PL = coupling loss to the serving cell (DL-RSRP association).
- Full load: each cell's band is split evenly over its UEs (FDMA); the
  interference at a gNB is the mean over RBs, each other-cell UE weighted by
  its share of the band. gNB NF 5 dB. Port-0, no fast fading: the uplink
  counterpart of the DL geometry, which is drawn dashed for reference.

![UL geometry CDFs](m1-geometry.png)

## Dense Urban-eMBB A (4 GHz, FDD 10 MHz, 52 PRB, 5 RB per UE)

Coupling loss p5 / p50 / p95: 81.7 / 99.4 / 114.5 dB.

| P0 (dBm) | alpha | UL geometry p5 (dB) | p50 | p95 | P_tx p5 (dBm) | p50 | power limited (%) | IoT median (dB) | IoT p95 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| -86 | 0.9 | -0.6 | 2.3 | 4.8 | -5.9 | 10.0 | 6 | 18.3 | 19.9 |
| -80 | 0.8 | -1.5 | 2.1 | 6.0 | -8.1 | 6.1 | 1 | 14.5 | 16.2 |
| -100 | 1.0 | 0.1 | 1.8 | 3.6 | -11.7 | 6.0 | 3 | 14.6 | 16.1 |
| -60 | 0.6 | -4.8 | 1.6 | 9.0 | -4.5 | 6.2 | 0 | 15.1 | 17.6 |

## UMa 3.5 GHz, 100 MHz (273 PRB, 27 RB per UE)

Coupling loss p5 / p50 / p95: 82.3 / 108.4 / 132.9 dB.

| P0 (dBm) | alpha | UL geometry p5 (dB) | p50 | p95 | P_tx p5 (dBm) | p50 | power limited (%) | IoT median (dB) | IoT p95 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| -86 | 0.9 | -23.9 | 0.9 | 10.6 | 5.1 | 23.0 | 67 | 13.1 | 16.2 |
| -80 | 0.8 | -21.8 | 2.6 | 9.7 | 2.9 | 23.0 | 53 | 10.9 | 13.5 |
| -100 | 1.0 | -21.3 | 3.1 | 7.8 | -0.6 | 23.0 | 57 | 10.6 | 12.9 |
| -60 | 0.6 | -22.6 | 1.1 | 12.5 | 6.4 | 22.2 | 46 | 11.4 | 15.4 |

## Reading

- The behaviour is the expected one for fractional power control: alpha = 1
  equalises the received PSD (a narrow geometry CDF; tested exactly), lower
  alpha with a higher P0 widens it, rewarding cell-centre UEs and costing
  the cell edge.
- On the 100 MHz carrier, 27 RB per UE at 23 dBm leaves the cell edge
  power limited (half to two thirds of the UEs at P_CMAX, 5th percentile
  near -22 dB): a scheduler that gives edge UEs fewer RBs (M2) is what
  recovers it.
- Dense Urban A's IoT of 15-18 dB at full load is high, but the full simulator
  shows that P0 = -86 dBm, alpha = 0.9 is not too aggressive: lower settings
  lose cell SE. See [results-m7-realistic-pc.md](results-m7-realistic-pc.md),
  which also lists the values used in published IMT-2020 evaluations (neither
  M.2412 nor TR 37.910 states them).
- Averaging the interference over RBs compresses the UL geometry CDF; the
  M2 slot loop uses the actual co-channel UE of each other cell per RB, and
  will widen it.

## Validation status

Unit tests check the TS 38.213 formula, clipping and headroom, the
numerology scaling, the interference / IoT / geometry against a brute-force
sum, the alpha = 1 equalisation and the noise-limited limit, and that each
uplink drop is the same random draw as the nrsls drop. A comparison against
published 3GPP uplink calibration curves is still open: no uplink reference
data is in the repository yet.

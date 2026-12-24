# M2-M4 results: uplink SU-MIMO, realistic SRS, MU-MIMO

Dense Urban-eMBB A (ITU-R M.2412, the `du-a` preset): 19 sites x 3 cells,
ISD 200 m, 4 GHz, FDD 10 MHz (52 PRB at 15 kHz), gNB 32 ports
(8,8,2,1,1;2,8), UE 4 ports (1,2,2) at 23 dBm (2 ports where noted), 10 UEs
per cell, P0 = -86 dBm, alpha = 0.9, 64QAM MCS table, full buffer. 4 drops
x 200 slots (60 warm-up) per row, 2,280 UEs, seed 1, run 2026-12-02 with
`run_ul_sls.py sim` / `examples/ul_full_buffer.py`; JSON in `results/`.
Table: `python examples/summarize_results.py results/m*.json`.

## Benchmark against TR 37.910 (ideal SRS)

| Scheme | ulsls cell SE (bit/s/Hz) | ulsls 5th pct | TR 37.910 cell SE (model A / B) | TR 37.910 5th pct |
| --- | --- | --- | --- | --- |
| 4x32 SU-MIMO, codebook | 10.35 | 0.53 | 9.88 / 9.23 | 0.42 / 0.43 |
| 2x32 SU-MIMO, codebook | 7.94 | 0.47 | 7.31 / 7.53 | 0.37 / 0.34 |

TR 37.910 Table 5.4.1.2.1-2(a), NR FDD, 2 to 3 companies per entry. With
ideal SRS `ulsls` is 5-12 % above the cell averages and 23-39 % above at the
5th percentile; with LS SRS (below) the 4-port case comes to 10.10 / 0.46,
2-9 % above the cell averages and 7-10 % above at the 5th percentile. Both ITU requirements (5.4 and 0.15) are met
with margin.

## All runs

| Run | Scheme | Cell SE | 5th pct UE SE | Median UE SE | Mean rank | BLER | UEs per allocation | Median IoT (dB) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| m2_cb2_ideal | 2T, codebook, full coherent, ideal SRS, SU | 7.94 | 0.473 | 0.749 | 2.00 | 0.031 | 1.00 | 18.6 |
| m2_cb4_ideal | 4T, codebook, full coherent, ideal SRS, SU | 10.35 | 0.531 | 0.976 | 3.78 | 0.098 | 1.00 | 18.7 |
| m2_svd_ideal | 4T, SVD, ideal SRS, SU | 10.67 | 0.592 | 1.012 | 3.76 | 0.103 | 1.00 | 18.7 |
| m3_cb4_ls | 4T, codebook, full coherent, LS SRS, SU | 10.10 | 0.460 | 0.953 | 3.73 | 0.094 | 1.00 | 18.6 |
| m3_cb4_partial_ls | 4T, codebook, partially coherent, LS SRS, SU | 9.14 | 0.330 | 0.857 | 4.00 | 0.099 | 1.00 | 18.6 |
| m3_cb4_non_ls | 4T, codebook, non-coherent, LS SRS, SU | 9.17 | 0.331 | 0.865 | 4.00 | 0.098 | 1.00 | 18.6 |
| m3_cb4_non_fp_ls | 4T, codebook, non-coherent, full power, LS SRS, SU | 9.16 | 0.328 | 0.863 | 4.00 | 0.099 | 1.00 | 18.6 |
| m3_nc_ls | 4T, non-codebook, LS SRS, SU | 10.33 | 0.488 | 0.976 | 3.65 | 0.099 | 1.00 | 18.7 |
| m3_svd_ls | 4T, SVD, LS SRS, SU | 10.26 | 0.498 | 0.970 | 3.63 | 0.100 | 1.00 | 18.7 |
| m4_mu_cb4_ideal | 4T, codebook, full coherent, ideal SRS, MU | 13.02 | 0.600 | 1.254 | 2.75 | 0.086 | 2.48 | 21.1 |
| m4_mu_cb4_ls | 4T, codebook, full coherent, LS SRS, MU | 12.40 | 0.549 | 1.193 | 2.75 | 0.088 | 2.38 | 20.9 |
| m4_mu_nc_ls | 4T, non-codebook, LS SRS, MU | 12.25 | 0.606 | 1.188 | 2.78 | 0.089 | 2.25 | 20.6 |
| m4_mu_svd_ls | 4T, SVD, LS SRS, MU | 12.24 | 0.594 | 1.178 | 2.76 | 0.090 | 2.25 | 20.6 |

## Findings

- **4 vs 2 UE ports:** +30 % cell SE and +12 % at the 5th percentile with
  32 gNB ports; the 2-port UE runs at rank 2 almost always and tops out the
  64QAM table (its BLER, 3 %, is below the target because OLLA cannot raise
  the MCS further).
- **Codebook vs non-codebook vs SVD (LS SRS):** a fully coherent UE with
  TPMI gets within 2 % of the SVD bound in cell SE, 8 % at the 5th
  percentile. Non-codebook (UE-side SVD + SRI) reaches the SVD result: with
  32 receive ports the gNB-side whitening adds little beyond the UE's own
  singular vectors.
- **UE coherence:** partially or non-coherent UEs lose 9-10 % cell SE and
  28 % at the 5th percentile; they almost always use rank 4 (the identity
  TPMI), so the Rel-16 full-power mode changes nothing here: rank 4 already
  transmits at full power. Full power matters for UEs that would pick a
  low rank, i.e. at the cell edge with fewer gNB ports or other power-control
  settings.
- **SRS estimation error:** LS SRS costs 2-4 % cell SE and 13-16 % at the
  5th percentile against ideal SRS (SU); with MU-MIMO 5 % and 9 %.
- **UL MU-MIMO:** pairing up to 4 UEs (rank <= 2 each) on an allocation
  gives +23 % cell SE and +19 % at the 5th percentile with LS SRS
  (codebook), with 2.4 UEs per allocation and 55 % of transmissions
  co-scheduled. The IoT rises by 2 dB since more UEs transmit at once.

## Model limits that matter for these numbers

DM-RS channel estimation at the receiver is ideal (its cost is in
[results-m7-realistic-pc.md](results-m7-realistic-pc.md)); there is no UE EVM; the
power control is open loop; the UE transmits on its precoder with Rel-15
power scaling. Inter-cell interference is explicit (full MIMO) from the UEs
of the 8 strongest other cells of each UE and wideband elsewhere.

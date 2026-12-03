# M5 results: FTP model 3 traffic

Dense Urban-eMBB A as in [results-m2-m4.md](results-m2-m4.md), 4-port
codebook-based PUSCH, LS SRS, FTP model 3: 0.5 MB files arriving at every UE
as a Poisson process of lambda files/s; 4 drops x 400 slots (60 warm-up),
channel refreshed every 20 slots. UPT = file size / (completion - arrival)
of every file that arrived after warm-up and completed.

| lambda (files/s/UE) | Scheme | Resource utilisation | Mean UPT (Mbit/s) | 5th pct UPT | Median UPT | Files counted | Still open | UEs per allocation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.6 | SU | 0.22 | 115.8 | 39.4 | 120.0 | 494 | 88 | 1.00 |
| 0.6 | MU | 0.22 | 116.7 | 48.7 | 117.3 | 494 | 80 | 1.21 |
| 1.4 | SU | 0.54 | 79.6 | 23.4 | 75.2 | 1143 | 343 | 1.00 |
| 1.4 | MU | 0.51 | 85.3 | 31.9 | 80.5 | 1143 | 253 | 1.45 |
| 2.0 | SU | 0.71 | 61.1 | 18.2 | 50.1 | 1615 | 707 | 1.00 |
| 2.0 | MU | 0.68 | 67.2 | 25.9 | 64.0 | 1615 | 472 | 1.71 |

MU-MIMO gains little at 22 % load (few UEs have data at once), and +7 to
+10 % mean UPT and +36 to +42 % 5th-percentile UPT at 51-71 % load.

Caveat: 400 slots are 0.4 s, short against a file's transfer time, so at the
higher loads many counted files are still open at the end (up to 44 %) and
the completed ones are the faster ones. The UPTs are therefore optimistic in
absolute terms; the SU / MU comparison uses the same arrivals. Longer runs
(`--slots 2000`) are needed for absolute numbers.

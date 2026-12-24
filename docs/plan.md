# UL_SLS plan

The full plan, with the reasoning, is the project document
"UL_SLS architecture and build plan" (2026-12-02). Summary:

| # | Milestone | Exit check |
| --- | --- | --- |
| M0 | Skeleton: package, `nrsls` pinned dependency, CI, config wrapper | the `nrsls` drop is reproduced bit for bit from `ulsls` (done) |
| M1 | UL large scale: power control (TS 38.213 7.1), UL coupling loss, IoT, UL SINR geometry | UE Tx power and UL SINR CDFs; power control unit tests (done, [results-m1.md](results-m1.md)) |
| M2 | Full-buffer UL SU-MIMO: SRS (ideal), codebook TPMI/TRI (2 and 4 ports), gNB MMSE-IRC, PF, OLLA, HARQ | cell SE vs TR 37.910 UL results (done, [results-m2-m4.md](results-m2-m4.md)); the single-link LLS regression is still open |
| M3 | SRS estimation error and aging, non-codebook PUSCH, coherence types, full-power modes, closed-loop TPC | ablation table (done; closed-loop TPC not yet) |
| M4 | UL MU-MIMO: SRS-based pairing, multi-UE IRC / SIC, MU OLLA | MU gain over SU (done) |
| M5 | FTP traffic, UPT, notebook, CLI | FTP model 3 + UPT and CLI done ([results-m5-ftp.md](results-m5-ftp.md)); a notebook is not written |
| M7 | Realistic power control and receiver: UE pathloss error, closed loop on received power, DM-RS channel and covariance estimation | open vs closed loop with errors, Dense Urban A vs TR 37.910 (done, [results-m7-realistic-pc.md](results-m7-realistic-pc.md)) |

What is reused from `nrsls` and what is new is listed in the project
document; the package layout follows `nrsls`:

```
ulsls/
  config/   ul_scenario.py   # nrsls scenario + UE power, gNB NF, PUSCH power control
  engine/   drop.py          # uplink view of the shared drop
  power/    pusch_pc.py      # TS 38.213 7.1.1 PUSCH power, headroom (SRS PC in M2)
  phy/      codebook_ul.py    # TS 38.211 TPMI tables, coherence, full power
            precoding.py      # TPMI / rank, non-codebook SRI, SVD, SINR from Gram
  engine/   ul_fullbuffer.py  # slot loop: SRS, PF, MU pairing, IRC, HARQ, OLLA, FTP
  engine/   geometry.py      # full-load UL geometry, IoT, multi-drop driver
```

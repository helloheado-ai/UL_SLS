# UL_SLS plan

The full plan, with the reasoning, is the project document
"UL_SLS architecture and build plan" (2026-12-02). Summary:

| # | Milestone | Exit check |
| --- | --- | --- |
| M0 | Skeleton: package, `nrsls` pinned dependency, CI, config wrapper | the `nrsls` drop is reproduced bit for bit from `ulsls` (done) |
| M1 | UL large scale: power control (TS 38.213 7.1), UL coupling loss, IoT, UL SINR geometry | UE Tx power and UL SINR CDFs; power control unit tests (done, [results-m1.md](results-m1.md)) |
| M2 | Full-buffer UL SU-MIMO: SRS (ideal), codebook TPMI/TRI (2 and 4 ports), gNB MMSE-IRC, PF, OLLA, HARQ | single-link regression vs the LLS abstraction; cell SE vs TR 37.910 UL results |
| M3 | SRS estimation error and aging, non-codebook PUSCH, coherence types, full-power modes, closed-loop TPC | ablation table |
| M4 | UL MU-MIMO: SRS-based pairing, multi-UE IRC / SIC, MU OLLA | MU gain over SU |
| M5 | FTP traffic, UPT, notebook, CLI | KPI tables as in the DL studies |

What is reused from `nrsls` and what is new is listed in the project
document; the package layout follows `nrsls`:

```
ulsls/
  config/   ul_scenario.py   # nrsls scenario + UE power, gNB NF, PUSCH power control
  engine/   drop.py          # uplink view of the shared drop
  power/    pusch_pc.py      # TS 38.213 7.1.1 PUSCH power, headroom (SRS PC in M2)
  phy/      (M2+) SRS, UL codebooks, TPMI / SRI selection, gNB receivers
  mac/      (M2+) power-aware PF scheduler, UL MU-MIMO pairing
  engine/   geometry.py      # full-load UL geometry, IoT, multi-drop driver
```

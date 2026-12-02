"""Markdown table of the M2-M4 campaign (results/*.json from run_ul_sls.py
or examples/ul_full_buffer.py).

    python examples/summarize_results.py results/m2_*.json results/m3_*.json ...
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def label(d: dict) -> str:
    parts = [f"{d.get('ue_ports', 4)}T", d.get("precoding", "codebook")]
    if d.get("precoding", "codebook") == "codebook":
        parts.append(f"{d.get('coherence', 'full')} coherent")
        if d.get("full_power"):
            parts.append("full power")
    parts.append(f"{d.get('srs', 'ideal')} SRS")
    parts.append("MU" if d.get("mu") else "SU")
    return ", ".join(parts)


def main(paths):
    rows = [(Path(p).stem, json.loads(Path(p).read_text())) for p in paths]
    print("| Run | Scheme | Cell SE (bit/s/Hz) | 5th pct UE SE | Median UE SE | "
          "Mean rank | BLER | UEs per alloc | Median IoT (dB) |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for name, d in rows:
        print(f"| {name} | {label(d)} | {d['cell_se']:.2f} | {d['ue_se_p5']:.3f} | "
              f"{d['ue_se_p50']:.3f} | {d['mean_rank']:.2f} | {d['bler_first']:.3f} | "
              f"{d.get('mean_group_size', 1.0):.2f} | {d['iot_db_p50']:.1f} |")


if __name__ == "__main__":
    main(sys.argv[1:])

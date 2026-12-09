"""Freeze ground-truth hashes for fixed seeds.

Re-run ONLY for an intentional generator change, and then write truth_v2.json instead of
overwriting v1 (logs record the generator version).
"""

import json
import pathlib

from ledgerline.gen.round import build_truth, plan_round, truth_sha256

SEEDS = [bytes([i]) * 32 for i in range(3)]
OUT = pathlib.Path(__file__).resolve().parents[1] / "tests" / "golden" / "truth_v1.json"

data = [
    {
        "seed": seed.hex(),
        "docs": [
            {"schema_id": p.schema_id, "tier": p.tier, "variant": p.variant,
             "defective": p.defective, "truth_sha256": truth_sha256(build_truth(p).truth)}
            for p in plan_round(seed, 8)
        ],
    }
    for seed in SEEDS
]
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
print(f"wrote {OUT}")

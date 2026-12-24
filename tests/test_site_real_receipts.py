"""The home page's real-receipt figures are the ones in docs/evidence/cord."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_figures_match_the_evidence():
    shown = json.loads((ROOT / "site/content/real-receipts.json").read_text(encoding="utf-8"))
    cord = ROOT / "docs/evidence/cord"
    report = json.loads((cord / "report.json").read_text(encoding="utf-8"))
    readme = (cord / "README.md").read_text(encoding="utf-8")
    for name, key in (("vlm", "vlm"), ("vlm-b", "vlmB")):
        scored = report["miners"][name]["whole_rupiah"]
        assert scored["receipts"] == shown["receipts"]
        assert f"{scored['acc']:.3f}" == shown[key]["real"]
        row = next(r for r in readme.splitlines() if r.startswith(f"| `{name}` ("))
        assert [c.strip(" *") for c in row.split("|")][2:5:2] == [
            shown[key]["real"], shown[key]["generated"]]

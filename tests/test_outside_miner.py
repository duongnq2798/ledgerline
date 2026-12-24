import json
from pathlib import Path

from scripts.outside_miner import longest_run, row
from scripts.site_samples import misread

ROOT = Path(__file__).resolve().parents[1]


def test_longest_run_counts_only_consecutive_rounds():
    assert longest_run([]) == (0, 0, 0)
    assert longest_run([7]) == (7, 7, 1)
    assert longest_run([1, 2, 4, 5, 6, 9]) == (4, 6, 3)


def test_row_reads_the_share_and_the_reasons():
    ok = {"valid": True, "score": 1.0, "reason": "", "status": 200}
    bad = {"valid": False, "score": 0.0, "reason": "", "status": 500}
    log = {"formula": "f", "payout": {"weights": {"out": 0.6, "a": 0.2, "b": 0.2}},
           "miners": [{"hotkey": "out", "uid": 14, "results": [ok, bad]},
                      {"hotkey": "a", "uid": 11, "results": [ok, ok]}]}
    r = row(5, log, "out", {"vlm": "a", "vlm_b": "b"})
    assert (r["share"], r["largest_share"], r["valid"], r["mean_score"]) == (0.6, True, 1, 0.5)
    assert r["failures"] == "http_500:1"
    assert (r["vlm_valid"], r["vlm_mean_score"], r["vlm_b_valid"]) == (2, 1.0, "")
    assert row(5, log, "gone", {}) is None


def test_the_published_claim_holds_in_the_committed_table():
    # README and home page: "paid more than all of ours together" in every round of the run
    s = json.loads((ROOT / "site/content/outside-miner.json").read_text(encoding="utf-8"))
    first, last, n = s["longest_run_over_half"]
    assert s["in_that_run"]["share"][0] > 0.5 and last - first + 1 == n
    assert s["hotkey"] not in json.loads(
        (ROOT / "site/content/roles.json").read_text(encoding="utf-8"))
    text = " ".join((ROOT / "docs/evidence/outside-miner/README.md").read_text("utf-8").split())
    assert f"For {n} rounds in a row, {first} to {last}" in text


def test_misread_lists_header_fields_then_rows():
    truth = {"total": 5, "seller": {"name": "A"}, "line_items": [{"amount": 2}, {"amount": 3}]}
    answer = {"total": 5, "seller": {"name": "B"}, "line_items": [{"amount": 2}, {"amount": 8}]}
    assert misread(answer, truth, ["seller.name"]) == [
        {"row": None, "field": "seller.name", "read": "B", "truth": "A"},
        {"row": 2, "field": "amount", "read": 8, "truth": 3}]

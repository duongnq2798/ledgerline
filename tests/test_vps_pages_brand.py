"""The three Python-rendered VPS pages in the shared brand (Plan 6 D20): they load nothing and
link off-site only to the public site."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ledgerline import brand
from ledgerline import selfcheck as sc
from ledgerline.gateway import pages
from ledgerline.validator.logs import publish_due, write_leaderboard, write_log

# the gateway's answer to a real call, byte for byte (the /try page shows it)
RECORDED = Path(__file__).resolve().parents[1] / "site" / "content" / "recorded-call.json"
HK = "5" * 48


def _one_published_round(tmp_path: Path) -> str:
    """The leaderboard page once one round is published (shape as in tests/validator/test_logs)."""
    log = {
        "version": "ll-round/1", "round": 1, "end_block": 100,
        "miners": [{"uid": 3, "hotkey": HK, "coldkey": "5Col", "results": [
            {"score": 0.9, "reason": "", "latency_s": 2.0}]}],
        "skills": {HK: 0.42},
        "weights": {"u16": {"3": 65535}, "status": "set",
                    "receipt": {"block_hash": "0xab", "extrinsic_id": "99-0001"}},
        "post_state": {"formula": "v1-syn", "baseline": {"n": {"syn": 1}, "ema": {"syn": 0.3},
                                                         "latencies": []},
                       "miners": {HK: {"n": {"syn": 1}, "ema": {"syn": 0.8},
                                       "latencies": [[2.0]]}}},
    }
    priv, pub = tmp_path / "rounds", tmp_path / "board"
    write_log(priv, log)
    assert publish_due(priv, pub, current_block=10_000, tempo=360) == [1]
    write_leaderboard(pub)
    return (pub / "index.html").read_text(encoding="utf-8")


def test_vps_pages_link_nowhere_but_the_site(monkeypatch, tmp_path):
    monkeypatch.setattr(brand, "SITE_URL", "https://ledgerline.example")
    lg = {"round": 3, "end_block": 9, "formula": "v4-syn-llr", "miners": [], "skills": {}}
    write_leaderboard(tmp_path)  # no published rounds yet
    out = [
        pages.upload_page(["receipt.v1"], [{"hotkey": HK, "skill": 0.5}], 10),
        pages.error_page(429, "ip_rate", "slow down"),
        sc.round_page(lg, 3, None, [1, 2, 3], "http://203.0.113.7:8100", "test", 697),
        sc.index_page([(3, None)]),
        (tmp_path / "index.html").read_text(encoding="utf-8"),
        pages.result_page("receipt.v1", json.loads(RECORDED.read_text(encoding="utf-8"))),
        _one_published_round(tmp_path),
    ]
    assert "Miners asked, in order" in out[5] and "<table" in out[6] and HK in out[6]
    for html in out:
        assert "<script" not in html and "src=" not in html and "url(" not in html
        hrefs = re.findall(r'href="([^"]*)"', html)
        assert [h for h in hrefs if "//" in h] == ["https://ledgerline.example"]
        assert brand.MARK_SVG in html
    assert '<p class="stamp none"><small>Round 3</small><b>NOT CHECKED</b>' in out[2]

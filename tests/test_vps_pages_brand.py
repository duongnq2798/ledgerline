"""The three Python-rendered VPS pages in the shared brand (Plan 6 D20): they load nothing and
link off-site only to the public site."""

from __future__ import annotations

import re

from ledgerline import brand
from ledgerline import selfcheck as sc
from ledgerline.gateway import pages
from ledgerline.validator.logs import write_leaderboard


def test_vps_pages_link_nowhere_but_the_site(monkeypatch, tmp_path):
    monkeypatch.setattr(brand, "SITE_URL", "https://ledgerline.example")
    lg = {"round": 3, "end_block": 9, "formula": "v4-syn-llr", "miners": [], "skills": {}}
    write_leaderboard(tmp_path)  # no published rounds yet
    out = [
        pages.upload_page(["receipt.v1"], [{"hotkey": "5" * 48, "skill": 0.5}], 10),
        pages.error_page(429, "ip_rate", "slow down"),
        sc.round_page(lg, 3, None, [1, 2, 3], "http://203.0.113.7:8100", "test", 697),
        sc.index_page([(3, None)]),
        (tmp_path / "index.html").read_text(encoding="utf-8"),
    ]
    for html in out:
        assert "<script" not in html and "src=" not in html and "url(" not in html
        hrefs = re.findall(r'href="([^"]*)"', html)
        assert [h for h in hrefs if "//" in h] == ["https://ledgerline.example"]
        assert brand.MARK_SVG in html
    assert '<p class="stamp none"><small>Round 3</small><b>NOT CHECKED</b>' in out[2]

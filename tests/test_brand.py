"""ledgerline/brand.py: the VPS pages' look, kept equal to the public site's tokens (Plan 6 D19)."""

from __future__ import annotations

import re
from pathlib import Path

from ledgerline import brand

CSS = (Path(__file__).resolve().parents[1] / "site" / "app" / "globals.css").read_text(
    encoding="utf-8")


def _block(start: int) -> dict[str, str]:
    body = CSS[start:CSS.index("}", start)]
    return dict(re.findall(r"--([a-z0-9-]+):\s*([^;]+);", body))


def test_tokens_equal_the_site():
    light = CSS.index("@media (prefers-color-scheme: light)")
    assert _block(CSS.index(":root {")) == brand.TOKENS["dark"]
    assert _block(light) == brand.TOKENS["light"]


def test_css_loads_nothing():
    for bad in ("url(", "@import", "@font-face", "http"):
        assert bad not in brand.CSS
    for theme in ("dark", "light"):
        for k, v in brand.TOKENS[theme].items():
            assert f"--{k}:{v};" in brand.CSS


def test_page_escapes_title_and_nav(monkeypatch):
    monkeypatch.setattr(brand, "SITE_URL", "")
    html = brand.page('<b>"x"</b>', "<p>body</p>", [('/a"b', "<i>n</i>")])
    assert "<title>&lt;b&gt;&quot;x&quot;&lt;/b&gt;</title>" in html
    assert 'href="/a&quot;b"' in html and "&lt;i&gt;n&lt;/i&gt;" in html
    assert "<p>body</p>" in html and "<script" not in html and "http" not in html


def test_site_link_only_when_set(monkeypatch):
    monkeypatch.setattr(brand, "SITE_URL", "https://ledgerline.example")
    assert '<a href="https://ledgerline.example">Public site</a>' in brand.page("t", "")


def test_stamp_words():
    assert '<p class="stamp MATCH">' in brand.stamp(7, "MATCH", "ab" * 32)
    assert "<b>MISMATCH</b>" in brand.stamp(7, "MISMATCH", "ab" * 32)
    s = brand.stamp(7, "none", "ab" * 32)
    assert '<p class="stamp none">' in s and "<b>NOT CHECKED</b>" in s
    assert "sha256 abababab</small>" in s and "Round 7" in s


def test_site_url_is_the_deployed_site():
    assert brand.SITE_URL.startswith("https://") and not brand.SITE_URL.endswith("/")

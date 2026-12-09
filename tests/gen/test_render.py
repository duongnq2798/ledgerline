import dataclasses
import html as htmlmod
import io
import unicodedata
from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image

from ledgerline.gen.doc import DocPlan
from ledgerline.gen.families import BUILDERS
from ledgerline.gen.fmt import format_amount, format_date, format_qty
from ledgerline.gen.render import Renderer, font_pack_hash, page_width, render_html
from ledgerline.gen.round import build_truth, plan_round
from ledgerline.schemas import SCHEMA_IDS, get_path, get_schema

SEED = bytes(range(32))
NOT_LITERAL = {"country_of_origin"}  # printed as a country name; GT is the ISO code


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFC", s).split())


@settings(max_examples=200)
@given(
    seed=st.binary(min_size=32, max_size=32),
    idx=st.integers(0, 7),
    fam=st.sampled_from(SCHEMA_IDS),
    defective=st.booleans(),
    variant=st.integers(0, 2),
)
def test_ground_truth_is_printed(seed, idx, fam, defective, variant):
    td = BUILDERS[fam](DocPlan(seed, idx, fam, "clean", variant, defective))
    page = norm(htmlmod.unescape(render_html(td)))
    for f in get_schema(fam).header:
        gt = get_path(td.truth, f.path)
        if gt is None or f.path in NOT_LITERAL or f.type not in ("text", "id"):
            continue
        assert norm(gt) in page, f.path
    for row in td.truth["line_items"]:
        assert norm(row["description"]) in page
    cur, style = td.truth["currency"], td.view["amount_style"]
    for key in ("subtotal", "tax_total", "total"):
        if td.truth[key] is not None:
            assert format_amount(td.truth[key], cur, style) in page, key
    issued = date.fromisoformat(td.truth["issue_date"])
    assert format_date(issued, td.view["date_style"]) in page
    for row, vrow in zip(td.truth["line_items"], td.view["lines"]):
        q_milli = round(row["quantity"] * 1000)
        assert any(format_qty(q_milli, qs) == vrow["quantity"] for qs in ("en", "vn"))
        assert norm(vrow["quantity"]) in page
        assert format_amount(row["unit_price"], cur, style) in page
        assert format_amount(row["amount"], cur, style) in page


@settings(max_examples=100)
@given(seed=st.binary(min_size=32, max_size=32), idx=st.integers(0, 7), variant=st.integers(0, 2))
def test_einvoice_qty_not_ambiguous_on_comma_documents(seed, idx, variant):
    fam = "vn_einvoice.v1"
    td = BUILDERS[fam](DocPlan(seed, idx, fam, "clean", variant, False))
    for row, vrow in zip(td.truth["line_items"], td.view["lines"]):
        q_milli = round(row["quantity"] * 1000)
        want = "en" if td.view["amount_style"] == "vn_comma" else "vn"
        assert vrow["quantity"] == format_qty(q_milli, want)
        if td.view["amount_style"] == "vn_comma":
            assert "," not in vrow["quantity"]


def test_html_escapes_markup():
    fam = "commercial_invoice.v1"
    td = BUILDERS[fam](DocPlan(SEED, 0, fam, "clean", 0, False))
    evil = dataclasses.replace(td, view={**td.view, "seller_name": "<script>alert(1)</script>"})
    out = render_html(evil)
    assert "<script>alert(1)</script>" not in out and "&lt;script&gt;" in out


def test_page_width():
    rc = [BUILDERS["receipt.v1"](DocPlan(SEED, i, "receipt.v1", "clean", 0, False))
          for i in range(60)]
    assert {page_width(t) for t in rc if not t.view["saas"]} == {576}
    assert {page_width(t) for t in rc if t.view["saas"]} == {1240}


def test_font_pack_hash_stable():
    assert font_pack_hash() == font_pack_hash() and len(font_pack_hash()) == 64


@pytest.mark.render
def test_render_png(renderer):
    td = BUILDERS["vn_einvoice.v1"](DocPlan(SEED, 0, "vn_einvoice.v1", "clean", 0, False))
    png = renderer.render(render_html(td), page_width(td))
    img = Image.open(io.BytesIO(png))
    assert img.format == "PNG" and img.width == 1240 and img.height > 400
    assert renderer.fonts_loaded()


@pytest.mark.render
def test_render_deterministic_on_one_machine(renderer):
    td = BUILDERS["receipt.v1"](DocPlan(SEED, 1, "receipt.v1", "clean", 1, False))
    html = render_html(td)
    assert renderer.render(html, page_width(td)) == renderer.render(html, page_width(td))


VI_CHARS = "ĐđƯưƠơĂăÂâÊêÔôàáạảãằắặẳẵầấậẩẫềếệểễồốộổỗờớợởỡừứựửữỳýỵỷỹìíịỉĩòóọỏõùúụủũ"


def test_fonts_cover_vietnamese():
    from fontTools.ttLib import TTFont

    from ledgerline.gen.render import FONT_DIR, FONT_FILES

    for name in FONT_FILES:
        cmap = TTFont(FONT_DIR / name).getBestCmap()
        missing = [c for c in VI_CHARS if ord(c) not in cmap]
        assert not missing, (name, missing)


@pytest.mark.render
def test_thermal_receipt_variants_differ(renderer):
    td = None
    for i in range(200):
        cand = BUILDERS["receipt.v1"](DocPlan(SEED, i, "receipt.v1", "clean", 0, False))
        if not cand.view["saas"]:
            td = cand
            break
    assert td is not None
    pngs = []
    for variant in range(3):
        t = BUILDERS["receipt.v1"](DocPlan(SEED, td.plan.doc_idx, "receipt.v1", "clean",
                                           variant, False))
        pngs.append(renderer.render(render_html(t), page_width(t)))
    assert len(set(pngs)) == 3


@pytest.mark.render
def test_external_requests_are_blocked(renderer):
    html = render_html(build_truth(plan_round(bytes(32))[0]))
    html = html.replace("</body>", '<img src="https://example.com/x.png"></body>')
    png = renderer.render(html, 800)
    assert png.startswith(b"\x89PNG")
    assert "https://example.com/x.png" in renderer.blocked


@pytest.mark.render
def test_render_thread_leaves_caller_loop_free(renderer):
    """Review C1: after a render, the calling thread can still asyncio.run (the probe)."""
    import asyncio

    from ledgerline.gen.render import RenderThread

    assert isinstance(renderer, RenderThread) and renderer.browser_version
    td = BUILDERS["receipt.v1"](DocPlan(SEED, 1, "receipt.v1", "clean", 1, False))
    assert renderer.render(render_html(td), page_width(td)).startswith(b"\x89PNG")

    async def noop():
        return "ok"

    assert asyncio.run(noop()) == "ok"


def test_enter_failure_stops_driver(monkeypatch):
    import playwright.sync_api as api

    stopped = []

    class FakePW:
        class chromium:
            @staticmethod
            def launch():
                raise RuntimeError("no browser")

        def stop(self):
            stopped.append(True)

    class Starter:
        def start(self):
            return FakePW()

    monkeypatch.setattr(api, "sync_playwright", lambda: Starter())
    with pytest.raises(RuntimeError, match="no browser"):
        Renderer().__enter__()
    assert stopped == [True]

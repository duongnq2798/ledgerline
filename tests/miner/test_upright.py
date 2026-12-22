"""Pages sent sideways or upside down are turned back; an upright page is never touched."""

import io

import numpy as np
import pytest
from PIL import Image

from ledgerline.gen.augment import augment
from ledgerline.gen.doc import DocPlan
from ledgerline.gen.prng import Stream
from ledgerline.gen.render import page_width, render_html
from ledgerline.gen.round import build_truth
from ledgerline.miner import upright as U

pytestmark = [pytest.mark.ocr, pytest.mark.render, pytest.mark.timeout(300)]
pytest.importorskip("rapidocr")
T = Image.Transpose


@pytest.fixture(scope="module")
def page(renderer):
    td = build_truth(DocPlan(bytes([7]) * 32, 0, "receipt.v2", "camera", 0, False))
    img, mime = augment(renderer.render(render_html(td), page_width(td)), "camera",
                        Stream(td.plan.seed, 0, "augment"))
    assert mime == "image/jpeg"
    return img


def turned(img, how, fmt="JPEG"):
    out = io.BytesIO()
    Image.open(io.BytesIO(img)).transpose(how).save(out, fmt, quality=95)
    return out.getvalue()


def gray(img):
    return np.asarray(Image.open(io.BytesIO(img)).convert("L"), np.int16)


def test_an_upright_page_is_sent_byte_for_byte(page):
    assert U.upright(page, "image/jpeg") == page


@pytest.mark.parametrize("how", [T.ROTATE_90, T.ROTATE_180, T.ROTATE_270])
@pytest.mark.parametrize("fmt,mime", [("JPEG", "image/jpeg"), ("PNG", "image/png")])
def test_a_turned_page_comes_back_upright_in_its_own_format(page, how, fmt, mime):
    out = U.upright(turned(page, how, fmt), mime)
    assert Image.open(io.BytesIO(out)).format == fmt
    want, got = gray(page), gray(out)
    assert got.shape == want.shape and np.abs(got - want).mean() < 4


def test_an_exif_turn_is_applied(page):
    im, out = Image.open(io.BytesIO(page)).transpose(T.ROTATE_90), io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6  # shown after a quarter turn clockwise
    im.save(out, "JPEG", quality=95, exif=exif)
    got = gray(U.upright(out.getvalue(), "image/jpeg"))
    assert got.shape == gray(page).shape and np.abs(got - gray(page)).mean() < 4


def test_what_cannot_be_read_is_left_alone(monkeypatch, page):
    assert U.upright(b"not an image", "image/png") == b"not an image"
    blank = io.BytesIO()
    Image.new("RGB", (300, 200), "white").save(blank, "PNG")
    assert U.upright(blank.getvalue(), "image/png") == blank.getvalue()

    def broken():
        raise RuntimeError("no model")

    monkeypatch.setattr(U, "_sessions", broken)
    assert U.upright(page, "image/jpeg") == page

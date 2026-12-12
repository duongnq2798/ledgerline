import io

import pytest
from PIL import Image, ImageDraw

from ledgerline.gen.augment import TIERS, augment
from ledgerline.gen.prng import Stream

SEED = bytes(range(32))


def sample_png() -> bytes:
    img = Image.new("RGB", (600, 400), "white")
    d = ImageDraw.Draw(img)
    for y in range(40, 380, 30):
        d.rectangle([40, y, 560, y + 12], fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.parametrize("tier", TIERS)
def test_deterministic_and_decodable(tier):
    png = sample_png()
    a, mime = augment(png, tier, Stream(SEED, 0, "aug"))
    b, _ = augment(png, tier, Stream(SEED, 0, "aug"))
    assert a == b
    assert mime == ("image/png" if tier == "clean" else "image/jpeg")
    img = Image.open(io.BytesIO(a))
    img.load()
    assert img.width >= 500 and img.height >= 300


def test_tiers_differ():
    png = sample_png()
    assert len({augment(png, t, Stream(SEED, 0, "aug"))[0] for t in TIERS}) == 3


def test_seed_changes_output():
    png = sample_png()
    a = augment(png, "camera", Stream(SEED, 0, "aug"))[0]
    b = augment(png, "camera", Stream(SEED, 1, "aug"))[0]
    assert a != b


def test_no_metadata():
    png = sample_png()
    clean = Image.open(io.BytesIO(augment(png, "clean", Stream(SEED, 0, "aug"))[0]))
    assert clean.text == {}
    jpg = Image.open(io.BytesIO(augment(png, "scan", Stream(SEED, 0, "aug"))[0]))
    assert "exif" not in jpg.info and "comment" not in jpg.info


def test_unknown_tier():
    with pytest.raises(ValueError):
        augment(sample_png(), "fax", Stream(SEED, 0, "aug"))

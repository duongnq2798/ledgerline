"""Difficulty tiers. clean, scan and camera change the image only; hard also changes the page
(more line items, a second date and a reference number next to the real ones, see gen/hard.py)
and then stamps, folds, photographs, shrinks and turns it. The ground truth of a page is the
same whatever happens to its image."""

from __future__ import annotations

import io
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .prng import Stream
from .render import FONT_DIR

TIERS = ("clean", "scan", "camera")  # the tiers of every formula before v5-hard-docs
HARD = "hard"
ALL_TIERS = (*TIERS, HARD)
STAMPS = ("PAID", "COPY", "RECEIVED", "ĐÃ THANH TOÁN", "BẢN SAO")


def _rng(s: Stream) -> np.random.Generator:
    return np.random.default_rng(int.from_bytes(s.bytes(8), "big"))


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _jpeg(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _scan(img: Image.Image, s: Stream) -> Image.Image:
    img = img.rotate(s.uniform(-3.0, 3.0), resample=Image.BICUBIC, expand=True,
                     fillcolor=(255, 255, 255))
    radius = s.uniform(0.0, 1.2)
    if radius > 0.15:
        img = img.filter(ImageFilter.GaussianBlur(radius))
    arr = np.asarray(img, dtype=np.int16).copy()
    rng = _rng(s)
    mask = rng.random(arr.shape[:2]) < s.uniform(0.0005, 0.004)
    arr[mask] = rng.choice(np.array([0, 255], dtype=np.int16), size=(int(mask.sum()), 1))
    arr += rng.normal(0.0, s.uniform(2.0, 8.0), size=arr.shape).astype(np.int16)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def _perspective_coeffs(dst, src) -> list[float]:
    """PIL PERSPECTIVE coefficients mapping output points (dst) to input points (src)."""
    a, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return np.linalg.solve(np.asarray(a, dtype=np.float64),
                           np.asarray(b, dtype=np.float64)).tolist()


def _camera(img: Image.Image, s: Stream) -> Image.Image:
    w, h = img.size
    m = 0.06
    dst = [(w * s.uniform(0, m), h * s.uniform(0, m)),
           (w * (1 - s.uniform(0, m)), h * s.uniform(0, m)),
           (w * (1 - s.uniform(0, m)), h * (1 - s.uniform(0, m))),
           (w * s.uniform(0, m), h * (1 - s.uniform(0, m)))]
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    bg = (s.randint(70, 140), s.randint(60, 120), s.randint(50, 100))
    img = img.transform((w, h), Image.PERSPECTIVE, _perspective_coeffs(dst, src),
                        resample=Image.BICUBIC, fillcolor=bg)
    arr = np.asarray(img, dtype=np.float32).copy()
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    theta = s.uniform(0.0, 2 * math.pi)
    g = math.cos(theta) * xx / w + math.sin(theta) * yy / h
    g = (g - g.min()) / max(1e-6, float(g.max() - g.min()))
    lo, hi = s.uniform(0.72, 0.9), s.uniform(0.98, 1.06)
    arr *= (lo + (hi - lo) * g)[..., None]

    if s.chance(0.6):
        x0, slope, width = s.uniform(0, w), s.uniform(-0.5, 0.5), s.uniform(0.1, 0.3) * w
        band = np.abs(xx - (x0 + slope * yy)) < width
        shade = np.where(band, s.uniform(0.65, 0.85), 1.0).astype(np.float32)
        shade_img = Image.fromarray((shade * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(25))
        arr *= (np.asarray(shade_img, dtype=np.float32) / 255.0)[..., None]

    rng = _rng(s)
    small = rng.normal(1.0, 0.04, size=(max(1, h // 16), max(1, w // 16)))
    tex_img = Image.fromarray(np.clip((small - 0.8) / 0.4 * 255, 0, 255).astype(np.uint8))
    tex = np.asarray(tex_img.resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0 * 0.4 + 0.8
    arr *= tex[..., None]

    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    if s.chance(0.4):  # hand-shake motion blur: horizontal or vertical 5-tap kernel
        line = [0.0] * 10 + [1.0] * 5 + [0.0] * 10
        kernel = line if s.chance(0.5) else [line[5 * c + r] for r in range(5) for c in range(5)]
        out = out.filter(ImageFilter.Kernel((5, 5), kernel, scale=5))
    return out


def _stamp(img: Image.Image, s: Stream) -> Image.Image:
    """A rubber stamp, printed over the lower two thirds of the page where the amounts are."""
    w, h = img.size
    text = s.choice(STAMPS)
    size = int(min(w, h) * s.uniform(0.06, 0.10))
    font = ImageFont.truetype(str(FONT_DIR / "BeVietnamPro-Bold.ttf"), size)
    x0, y0, x1, y1 = font.getbbox(text)
    pad = max(6, size // 3)
    layer = Image.new("RGBA", (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), (0, 0, 0, 0))
    color = s.choice(((190, 30, 35), (35, 60, 165), (120, 30, 120)))
    ink = (*color, s.randint(120, 185))
    draw = ImageDraw.Draw(layer)
    draw.rectangle((2, 2, layer.width - 3, layer.height - 3), outline=ink,
                   width=max(3, size // 12))
    draw.text((pad - x0, pad - y0), text, font=font, fill=ink)
    layer = layer.rotate(s.uniform(-25.0, 25.0), resample=Image.BICUBIC, expand=True)
    x = s.randint(0, max(0, w - layer.width))
    top = h // 3
    y = s.randint(top, max(top, h - layer.height))
    out = img.convert("RGBA")
    out.alpha_composite(layer, (x, y))
    return out.convert("RGB")


def _fold(img: Image.Image, s: Stream) -> Image.Image:
    """One or two paper folds: a dark crease with a lit edge beside it."""
    arr = np.asarray(img, dtype=np.float32).copy()
    h, w = arr.shape[:2]
    for _ in range(s.randint(1, 2)):
        if s.chance(0.7):  # across the page
            c, n = s.uniform(0.25, 0.75) * h, h
            d = np.abs(np.arange(n, dtype=np.float32) - c)
            prof = (1.0 - s.uniform(0.12, 0.25) * np.exp(-(d / 2.5) ** 2)
                    + 0.05 * np.exp(-((d - 6.0) / 4.0) ** 2))
            arr *= prof[:, None, None]
        else:
            c, n = s.uniform(0.3, 0.7) * w, w
            d = np.abs(np.arange(n, dtype=np.float32) - c)
            prof = (1.0 - s.uniform(0.12, 0.25) * np.exp(-(d / 2.5) ** 2)
                    + 0.05 * np.exp(-((d - 6.0) / 4.0) ** 2))
            arr *= prof[None, :, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


# One page in three is turned: mostly a quarter turn, rarely upside down. Measured on
# 2026-12-19, a VLM miner read every unturned hard page and about 0.43 of turned ones; more
# turns would make the tier a test of one preprocessing step.
_TURNS = (*(None,) * 8, Image.Transpose.ROTATE_90, Image.Transpose.ROTATE_90,
          Image.Transpose.ROTATE_270, Image.Transpose.ROTATE_180)


def _hard(img: Image.Image, s: Stream) -> Image.Image:
    """A stamped, folded page, photographed (the camera tier), shrunk, and sometimes turned
    sideways or upside down, as phone uploads are."""
    img = _fold(_stamp(img, s.child("stamp")), s.child("fold"))
    img = _camera(img, s.child("camera"))
    f = s.uniform(0.6, 0.8)
    img = img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))),
                     Image.LANCZOS)
    turn = s.choice(_TURNS)
    return img if turn is None else img.transpose(turn)


def augment(png: bytes, tier: str, s: Stream) -> tuple[bytes, str]:
    if tier not in ALL_TIERS:
        raise ValueError(f"unknown tier {tier!r}")
    img = Image.open(io.BytesIO(png)).convert("RGB")
    if tier == "clean":
        return _png(img), "image/png"
    if tier == "scan":
        return _jpeg(_scan(img, s.child("scan")), s.randint(40, 80)), "image/jpeg"
    if tier == HARD:
        return _jpeg(_hard(img, s.child("hard")), s.randint(45, 70)), "image/jpeg"
    return _jpeg(_camera(img, s.child("camera")), s.randint(60, 90)), "image/jpeg"

"""Difficulty tiers. Image-only: ground truth never changes."""

from __future__ import annotations

import io
import math

import numpy as np
from PIL import Image, ImageFilter

from .prng import Stream

TIERS = ("clean", "scan", "camera")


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


def augment(png: bytes, tier: str, s: Stream) -> tuple[bytes, str]:
    if tier not in TIERS:
        raise ValueError(f"unknown tier {tier!r}")
    img = Image.open(io.BytesIO(png)).convert("RGB")
    if tier == "clean":
        return _png(img), "image/png"
    if tier == "scan":
        return _jpeg(_scan(img, s.child("scan")), s.randint(40, 80)), "image/jpeg"
    return _jpeg(_camera(img, s.child("camera")), s.randint(60, 90)), "image/jpeg"

"""Turn a page that was sent sideways or upside down back upright before a model reads it.

A vision model reads the figures on a turned page but loses the labels beside them: on
2026-12-22 deepseek-flash placed both the tax and the service charge on 8 of 11 upright hard
receipts and on 1 of 13 turned ones (docs/evidence/service-charge). Two small models that ship
with RapidOCR (the `ocr` extra) find the turn: text boxes on a 480 px copy give the direction of
the lines, and the line classifier tells upright from upside down.

An upright page is returned byte for byte, and so is anything that cannot be read: a wrong turn
would cost more than a missed one, so a page is only flipped when the classifier is sure.
"""

from __future__ import annotations

import io
import logging
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage

log = logging.getLogger("ledgerline.miner")

DET, CLS = "PP-OCRv6_det_small.onnx", "ch_ppocr_mobile_v2.0_cls_mobile.onnx"
SIDE = 480  # longest side the text detector sees
MAX_PIXELS = 40_000_000
MIN_BOXES = 3
MAX_LINES = 24
SURE = 0.3  # mean of (2p - 1) over the lines before a page that reads left to right is flipped


@cache
def _sessions() -> tuple[Any, Any]:
    import importlib.util

    import onnxruntime as ort

    spec = importlib.util.find_spec("rapidocr")
    if spec is None or spec.origin is None:
        raise RuntimeError("rapidocr is not installed")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1  # the miner shares its machine
    opts.log_severity_level = 3
    models = Path(spec.origin).parent / "models"
    det, cls = (ort.InferenceSession(str(models / m), opts, providers=["CPUExecutionProvider"])
                for m in (DET, CLS))
    return det, cls


def _run(session: Any, x: np.ndarray) -> np.ndarray:
    return session.run(None, {session.get_inputs()[0].name: x})[0]


def _boxes(im: Image.Image, det: Any) -> list[tuple[float, float, float, float]]:
    """Text boxes as x, y, width, height in the image's own pixels."""
    f = SIDE / max(im.size)
    w, h = (max(32, round(s * f / 32) * 32) for s in im.size)
    a = np.asarray(im.resize((w, h), Image.Resampling.BILINEAR), np.float32)[:, :, ::-1] / 255
    a = (a - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
    prob = _run(det, a.astype(np.float32).transpose(2, 0, 1)[None])[0, 0]
    labels, _ = ndimage.label(prob > 0.3, structure=np.ones((3, 3)))
    fx, fy = im.width / w, im.height / h
    out = []
    for ys, xs in ndimage.find_objects(labels):
        bw, bh = xs.stop - xs.start, ys.stop - ys.start
        if bw * bh >= 30:
            out.append((xs.start * fx, ys.start * fy, bw * fx, bh * fy))
    return out


def _line(im: Image.Image, box: tuple[float, float, float, float],
          sideways: bool) -> np.ndarray | None:
    """One text line as the classifier wants it (3 x 48 x 192), or None if it is too short."""
    x, y, w, h = box
    pad = 0.25 * min(w, h) + 1
    c = im.crop((max(0, int(x - pad)), max(0, int(y - pad)),
                 min(im.width, int(x + w + pad)), min(im.height, int(y + h + pad))))
    if sideways:
        c = c.transpose(Image.Transpose.ROTATE_90)
    if c.width < 1.5 * c.height:
        return None
    if c.width > 4 * c.height:
        left = (c.width - 4 * c.height) // 2
        c = c.crop((left, 0, left + 4 * c.height, c.height))
    width = min(192, max(1, round(c.width * 48 / c.height)))
    out = np.zeros((3, 48, 192), np.float32)
    a = np.asarray(c.resize((width, 48), Image.Resampling.BILINEAR), np.float32)
    out[:, :, :width] = ((a / 255 - 0.5) / 0.5).transpose(2, 0, 1)
    return out


def quarter_turns(im: Image.Image) -> int:
    """Quarter turns counter-clockwise that make the page upright: 0 to 3, 0 when unsure."""
    det, cls = _sessions()
    boxes = _boxes(im, det)
    if len(boxes) < MIN_BOXES:
        return 0
    sideways = sum(h - w for _, _, w, h in boxes) > 0
    boxes.sort(key=lambda b: -b[2] * b[3])
    lines = [x for b in boxes[:MAX_LINES] if (x := _line(im, b, sideways)) is not None]
    if not lines:
        return 0
    flipped = float((_run(cls, np.stack(lines))[:, 1] * 2 - 1).mean())
    if sideways:  # one of the two turns is right, so take the likelier
        return 3 if flipped > 0 else 1
    return 2 if flipped > SURE else 0


_TURN = {1: Image.Transpose.ROTATE_90, 2: Image.Transpose.ROTATE_180,
         3: Image.Transpose.ROTATE_270}


def upright(image: bytes, mime: str) -> bytes:
    """The page upright, in the format it came in; the same bytes if it is upright already."""
    try:
        with Image.open(io.BytesIO(image)) as raw:
            if raw.width * raw.height > MAX_PIXELS:
                return image
            exif_turn = raw.getexif().get(0x0112, 1) not in (0, 1)
            im = ImageOps.exif_transpose(raw).convert("RGB")
        k = quarter_turns(im)
        if k == 0 and not exif_turn:
            return image
        out = io.BytesIO()
        (im if k == 0 else im.transpose(_TURN[k])).save(
            out, "PNG" if mime == "image/png" else "JPEG", quality=95)
        return out.getvalue()
    except Exception as e:  # noqa: BLE001 - untrusted image or missing model: send it as it came
        log.warning("page not turned: %s", type(e).__name__)
        return image

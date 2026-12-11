"""Gateway uploads: sniff, cap and normalise one photo or a one-page PDF (spec §10, G5, G7).

Everything here works on bytes in memory. Nothing is written to disk or to a log: the caller
logs only the size, the type and the sha256 that `Prepared` carries.

Caps, all applied before any miner call:
- the upload itself: at most MAX_UPLOAD_BYTES, and a PNG, a JPEG or a PDF by its magic bytes
  (the declared content type is ignored);
- decoded pixels: at most MAX_PIXELS, checked from the image header before anything is
  decoded, so a small file that would decode to a huge bitmap (a decompression bomb) is refused
  first; Pillow's own bomb check (2 x Image.MAX_IMAGE_PIXELS) is mapped to the same error;
- an image's long side is at most MAX_ASPECT times its short side (header check, before
  decoding), and it is scaled down to MAX_SIDE before anything else touches its pixels;
- a PDF has exactly one page of at most pdfrender.MAX_PDF_POINTS per side, rendered at most
  MAX_SIDE pixels on its long side, in a child process with a wall timeout (PDF_TIMEOUT) and,
  on POSIX, address-space and CPU limits;
- what the miner gets: the long side scaled down to MAX_SIDE, EXIF (GPS, camera) dropped,
  re-encoded to at most protocol.models.MAX_IMAGE_BYTES, the validator's own image cap.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

from ..protocol.models import MAX_IMAGE_BYTES
from . import pdfrender

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # a 12 MP phone JPEG is 2-6 MB
MAX_PIXELS = 50_000_000  # decoded; 12 MP phones are far below, 50 MP sensors just fit
MAX_SIDE = pdfrender.MAX_SIDE  # long side sent to the miner (2048)
JPEG_QUALITIES = (90, 80, 70)
HEIF_BRANDS = (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1", b"avif")
MAX_ASPECT = 8  # long side / short side of an image upload
PDF_TIMEOUT = 10.0  # seconds of wall time for the PDF child process
PDF_CMD = [sys.executable, "-m", "ledgerline.gateway.pdfrender"]


class UploadRejected(ValueError):
    """An upload the gateway will not send to a miner. `status` is the HTTP status, `code` a
    stable machine-readable reason, `detail` one plain sentence for the person."""

    def __init__(self, status: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


@dataclass(frozen=True)
class Prepared:
    image: bytes  # what the miner gets
    mime: str  # "image/png" or "image/jpeg"
    kind: str  # the upload's type: "png", "jpeg" or "pdf"
    upload_bytes: int
    upload_sha256: str
    width: int
    height: int


def sniff(data: bytes) -> str:
    """The upload's type from its first bytes: png, jpeg, pdf, heif or unknown."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data[4:8] == b"ftyp" and data[8:12] in HEIF_BRANDS:
        return "heif"
    return "unknown"


def _too_many(w: int, h: int) -> UploadRejected:
    return UploadRejected(413, "too_many_pixels",
                          f"the image is {w}x{h} pixels; the limit is {MAX_PIXELS:,} pixels")


def _reduce(im: Any, factor: int) -> Any:
    """Box-reduce by an integer factor. Pillow premultiplies alpha on a full-size copy first, so
    an image with alpha is reduced in strips to keep that copy small."""
    from PIL import Image

    if im.mode not in ("RGBA", "LA", "PA"):
        return im.reduce(factor)
    w, h = im.size
    out = Image.new(im.mode, (-(-w // factor), -(-h // factor)))
    step = factor * 128
    for y in range(0, h, step):
        out.paste(im.crop((0, y, w, min(y + step, h))).reduce(factor), (0, y // factor))
    return out


def _shrink(im: Any, kind: str) -> Any:
    """Load `im` at no more than MAX_SIDE on the long side, as cheaply as the format allows.

    Scaling down happens here, before EXIF transposing, flattening and colour conversion, so
    those run on the small image. The box is square, so EXIF orientations 5-8 (which swap the
    width and height) need no special case. A JPEG is decoded at 1/2, 1/4 or 1/8 scale by
    draft(), asking for the proportional target size so a thin image shrinks too."""
    from PIL import Image

    w, h = im.size
    if im.mode == "P":  # palette images resize by nearest neighbour: go to RGB(A) first
        im = im.convert("RGBA" if "transparency" in im.info else "RGB")
    elif im.mode == "1":
        im = im.convert("L")
    if max(w, h) > MAX_SIDE:
        k = MAX_SIDE / max(w, h)
        if kind == "jpeg":
            im.draft("RGB", (max(1, int(w * k)), max(1, int(h * k))))
        if kind != "jpeg" and max(im.size) >= 2 * MAX_SIDE:
            small = _reduce(im, max(im.size) // MAX_SIDE)
            small.info = im.info
            im = small
        im.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)  # in place
    im.load()
    return im


def _open_image(data: bytes, kind: str) -> Any:
    from PIL import Image

    try:
        im = Image.open(io.BytesIO(data), formats=["PNG" if kind == "png" else "JPEG"])
    except Image.DecompressionBombError as e:
        raise UploadRejected(413, "too_many_pixels",
                             f"the image is over {MAX_PIXELS:,} pixels") from e
    w, h = im.size
    if w * h > MAX_PIXELS:  # from the header: nothing has been decoded yet
        raise _too_many(w, h)
    if max(w, h) > MAX_ASPECT * min(w, h):  # also from the header
        raise UploadRejected(422, "bad_aspect", f"the image is {w}x{h}; its long side may be "
                             f"at most {MAX_ASPECT} times its short side")
    return _shrink(im, kind)


def _render_pdf(data: bytes) -> Any:
    """Render the PDF's one page in a child process (PDFium is not thread-safe, can be slow and
    can crash): bytes in on stdin, PNG bytes out on stdout, killed after PDF_TIMEOUT seconds."""
    from PIL import Image

    if importlib.util.find_spec("pypdfium2") is None:
        raise UploadRejected(415, "pdf_unavailable", "PDF uploads are not enabled on this "
                             "gateway (the 'pdf' extra is not installed)")
    try:
        r = subprocess.run(PDF_CMD, input=data, capture_output=True, check=False,
                           timeout=PDF_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise UploadRejected(422, "pdf_unreadable", f"the PDF took longer than {PDF_TIMEOUT:g} "
                             "seconds to render") from e
    except OSError as e:
        raise UploadRejected(422, "pdf_unreadable", "the PDF renderer could not be started "
                             f"({type(e).__name__})") from e
    if r.returncode != 0:
        code, _, detail = r.stderr.decode("utf-8", "replace").strip().partition("	")
        if r.returncode == pdfrender.EXIT_REFUSED and code in pdfrender.REFUSALS:
            raise UploadRejected(*pdfrender.REFUSALS[code], detail[:200])
        raise UploadRejected(422, "pdf_unreadable", "the PDF could not be rendered (renderer "
                             f"exit code {r.returncode})")
    try:
        im = Image.open(io.BytesIO(r.stdout), formats=["PNG"])
        im.load()
    except Exception as e:
        raise UploadRejected(422, "pdf_unreadable", "the PDF renderer returned no usable "
                             f"image ({type(e).__name__})") from e
    return im


def _normalise(im: Any) -> Any:
    """Upright (EXIF orientation applied), RGB on white, and no metadata carried over (im.info
    is dropped, so no EXIF, GPS or comments reach the miner). `im` is already at most MAX_SIDE
    on its long side; the work here is on that small image."""
    from PIL import Image, ImageOps

    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        im = Image.new("RGB", rgba.size, "white")
        im.paste(rgba, mask=rgba.getchannel("A"))
    elif im.mode != "RGB":
        im = im.convert("RGB")
    im.info = {}
    return im


def _encode(im: Any, prefer_png: bool) -> tuple[bytes, str]:
    if prefer_png:  # text stays crisp; a photo-like page may be too big and goes to JPEG
        buf = io.BytesIO()
        im.save(buf, "PNG")
        if buf.tell() <= MAX_IMAGE_BYTES:
            return buf.getvalue(), "image/png"
    for q in JPEG_QUALITIES:
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q)
        if buf.tell() <= MAX_IMAGE_BYTES:
            return buf.getvalue(), "image/jpeg"
    raise UploadRejected(413, "too_detailed", "the image does not fit the miners' 3 MiB limit "
                         "even as a JPEG at quality 70")


def prepare_upload(data: bytes) -> Prepared:
    """Check and convert one upload. Raises UploadRejected; never writes anything."""
    if not data:
        raise UploadRejected(400, "empty", "no file was uploaded")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadRejected(413, "too_large", f"the file is over {MAX_UPLOAD_BYTES:,} bytes")
    kind = sniff(data)
    if kind == "heif":
        raise UploadRejected(415, "heic", "HEIC/HEIF photos are not supported: upload a JPEG "
                             "(phone browsers convert to JPEG when you pick the photo here)")
    if kind == "unknown":
        raise UploadRejected(415, "unsupported_type", "upload a PNG or JPEG photo, or a "
                             "one-page PDF")
    try:
        im = _render_pdf(data) if kind == "pdf" else _open_image(data, kind)
        im = _normalise(im)
        out, mime = _encode(im, prefer_png=kind != "jpeg")
    except UploadRejected:
        raise
    except Exception as e:  # hostile input: any decoder failure is a 422
        raise UploadRejected(422, "undecodable", "the file could not be decoded as an image "
                             f"({type(e).__name__})") from e
    return Prepared(out, mime, kind, len(data), hashlib.sha256(data).hexdigest(), *im.size)

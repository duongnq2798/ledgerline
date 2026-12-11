"""Gateway uploads: sniff, cap and normalise one photo or a one-page PDF (spec §10, G5, G7).

Everything here works on bytes in memory. Nothing is written to disk or to a log: the caller
logs only the size, the type and the sha256 that `Prepared` carries.

Caps, all applied before any miner call:
- the upload itself: at most MAX_UPLOAD_BYTES, and a PNG, a JPEG or a PDF by its magic bytes
  (the declared content type is ignored);
- decoded pixels: at most MAX_PIXELS, checked from the image header before anything is
  decoded, so a small file that would decode to a huge bitmap (a decompression bomb) is refused
  first; Pillow's own bomb check (2 x Image.MAX_IMAGE_PIXELS) is mapped to the same error;
- a PDF has exactly one page of at most MAX_PDF_POINTS per side, and is rendered at most
  MAX_SIDE pixels on its long side;
- what the miner gets: the long side scaled down to MAX_SIDE, EXIF (GPS, camera) dropped,
  re-encoded to at most protocol.models.MAX_IMAGE_BYTES, the validator's own image cap.
"""

from __future__ import annotations

import hashlib
import io
import threading
from dataclasses import dataclass
from typing import Any

from ..protocol.models import MAX_IMAGE_BYTES

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # a 12 MP phone JPEG is 2-6 MB
MAX_PIXELS = 50_000_000  # decoded; 12 MP phones are far below, 50 MP sensors just fit
MAX_SIDE = 2048  # long side sent to the miner; the validator's pages are ~1240 px wide
MAX_PDF_POINTS = 14_400.0  # 200 inches: PDF user units are 1/72 inch
PDF_MAX_SCALE = 300 / 72  # never render a PDF above 300 dpi
JPEG_QUALITIES = (90, 80, 70)
HEIF_BRANDS = (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1", b"avif")
# PDFium is not thread-safe: every PDF call runs under this lock, one document at a time.
_PDF_LOCK = threading.Lock()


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
    if kind == "jpeg":
        im.draft("RGB", (MAX_SIDE, MAX_SIDE))  # decode big JPEGs at 1/2, 1/4 or 1/8 scale
    im.load()
    return im


def _render_pdf(data: bytes) -> Any:
    try:
        import pypdfium2 as pdfium
    except ImportError as e:
        raise UploadRejected(415, "pdf_unavailable", "PDF uploads are not enabled on this "
                             "gateway (the 'pdf' extra is not installed)") from e
    with _PDF_LOCK:
        try:
            pdf = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as e:
            raise UploadRejected(422, "pdf_unreadable", "the PDF could not be opened (damaged "
                                 "or password-protected)") from e
        try:
            if len(pdf) != 1:
                raise UploadRejected(422, "pdf_pages", f"the PDF has {len(pdf)} pages; upload "
                                     "a single page")
            page = pdf[0]
            try:
                w, h = page.get_size()
                if not (0 < w <= MAX_PDF_POINTS and 0 < h <= MAX_PDF_POINTS):
                    raise UploadRejected(422, "pdf_page_size", "the PDF page size is out of "
                                         "range")
                bitmap = page.render(scale=min(PDF_MAX_SCALE, MAX_SIDE / max(w, h)))
                try:
                    return bitmap.to_pil().convert("RGB")  # a copy: the bitmap is closed next
                finally:
                    bitmap.close()
            finally:
                page.close()
        finally:
            pdf.close()


def _normalise(im: Any) -> Any:
    """Upright (EXIF orientation applied), RGB on white, long side at most MAX_SIDE, and no
    metadata carried over (im.info is dropped, so no EXIF, GPS or comments reach the miner)."""
    from PIL import Image, ImageOps

    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        im = Image.new("RGB", rgba.size, "white")
        im.paste(rgba, mask=rgba.getchannel("A"))
    elif im.mode != "RGB":
        im = im.convert("RGB")
    if max(im.size) > MAX_SIDE:
        im = im.copy()
        im.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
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

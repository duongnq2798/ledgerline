"""Gateway uploads: sniff, cap and normalise one photo or a one-page PDF (spec §10, G5, G7).

Everything here works on bytes in memory. Nothing is written to disk or to a log: the caller
logs only the size, the type and the sha256 that `Prepared` carries.

The gateway process never decodes an upload (final review C1): a decoder has no time limit of
its own, and a thread that runs one cannot be cancelled. Every PNG, JPEG and PDF is decoded,
normalised and re-encoded in a child process (`ledgerline.gateway.decode`). On POSIX the child
caps its own address space and CPU time, and the parent kills it after DECODE_TIMEOUT seconds of
wall time.

Caps, all applied before any miner call:
- the upload itself: at most MAX_UPLOAD_BYTES, and a PNG, a JPEG or a PDF by its magic bytes
  (the declared content type is ignored);
- a JPEG's structure, read here from its markers without decoding: at most MAX_JPEG_SCANS
  scans (a progressive JPEG with thousands of tiny scans decodes for minutes) and at most
  MAX_JPEG_SEGMENTS marker segments before the first scan;
- in the child, decoded pixels: at most MAX_PIXELS, checked from the image header before
  anything is decoded, so a small file that would decode to a huge bitmap (a decompression
  bomb) is refused first; Pillow's own bomb check (2 x Image.MAX_IMAGE_PIXELS) is mapped to the
  same error;
- in the child, an image's long side is at most MAX_ASPECT times its short side (header check,
  before decoding), and it is scaled down to MAX_SIDE before anything else touches its pixels;
- in the child, a PDF has exactly one page of at most pdfrender.MAX_PDF_POINTS per side,
  rendered at most MAX_SIDE pixels on its long side;
- what the miner gets: the long side scaled down to MAX_SIDE, EXIF (GPS, camera) dropped,
  re-encoded to at most protocol.models.MAX_IMAGE_BYTES, the validator's own image cap.

Codes (`UploadRejected.code`): empty, too_large, heic, unsupported_type, jpeg_structure and
pdf_unavailable from here; too_many_pixels, bad_aspect, undecodable, too_detailed,
pdf_unavailable, pdf_unreadable, pdf_pages and pdf_page_size from the child (decode.REFUSALS).
A child that crashes, times out or replies with anything else is a 422: pdf_unreadable for a
PDF, undecodable for an image.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

from ..protocol.models import MAX_IMAGE_BYTES
from . import decode

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # a 12 MP phone JPEG is 2-6 MB
MAX_PIXELS = 50_000_000  # decoded; 12 MP phones are far below, 50 MP sensors just fit
MAX_SIDE = 2048  # long side sent to the miner; the validator's pages are ~1240 px wide
JPEG_QUALITIES = (90, 80, 70)
HEIF_BRANDS = (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1", b"avif")
MAX_ASPECT = 8  # long side / short side of an image upload
MAX_JPEG_SCANS = 64  # libjpeg's progressive default is 10 scans (6 for greyscale)
MAX_JPEG_SEGMENTS = 500  # marker segments before the first scan; a photo has about 10-20
DECODE_TIMEOUT = 10.0  # seconds of wall time for the decode child
DECODE_CMD = [sys.executable, "-I", "-m", "ledgerline.gateway.decode"]
_MARKER = re.compile(rb"\xff+(.)", re.DOTALL)  # fill bytes, then the marker's own byte
_MAGIC = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}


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


def jpeg_structure(data: bytes) -> str:
    """Why a JPEG's structure is refused, or "". Markers only, never pixels, and at most
    MAX_JPEG_SEGMENTS steps, so this is fast whatever the input.

    Scans: each starts with an SOS marker (FF DA). Byte stuffing puts 0x00 or a restart marker
    after every 0xFF inside entropy-coded data, so FF DA never occurs there: a count over the
    whole file can only over-count (an EXIF thumbnail's scan counts too).
    Segments: the walk from SOI to the first SOS. Fill bytes (runs of 0xFF) are skipped as one
    step; where a marker belongs but none is, the walk resyncs at the next 0xFF as Pillow does,
    and that junk run counts as a step too."""
    scans = data.count(b"\xff\xda")
    if scans > MAX_JPEG_SCANS:
        return f"the JPEG has {scans} scans; at most {MAX_JPEG_SCANS} are accepted"
    i = 2
    for _ in range(MAX_JPEG_SEGMENTS + 1):  # each segment, then the first SOS
        m = _MARKER.match(data, i)
        if m is None:  # junk where a marker belongs
            i = data.find(b"\xff", i + 1)
            if i < 0:
                return ""
            continue
        marker, i = m.group(1)[0], m.end()
        if marker in (0xDA, 0xD9):  # the first scan, or the end of the image
            return ""
        if marker in (0x00, 0x01) or 0xD0 <= marker <= 0xD8:  # no length field
            continue
        if i + 2 > len(data):
            return ""
        i += int.from_bytes(data[i:i + 2], "big")  # the length counts its own two bytes
    return (f"the JPEG has more than {MAX_JPEG_SEGMENTS} marker segments before its image "
            "data")


def _caps(kind: str) -> dict[str, Any]:
    """The request line for the decode child: what to decode and every cap it applies."""
    return {"kind": kind, "max_pixels": MAX_PIXELS, "max_side": MAX_SIDE,
            "max_aspect": MAX_ASPECT, "max_bytes": MAX_IMAGE_BYTES,
            "jpeg_qualities": list(JPEG_QUALITIES)}


def _decode_in_child(data: bytes, kind: str) -> tuple[bytes, str, int, int]:
    """(image, mime, width, height) from the decode child (protocol in `decode`), or
    UploadRejected: the child's own refusal, or a generic 422 for anything else."""
    generic, what = ("pdf_unreadable", "PDF") if kind == "pdf" else ("undecodable", "image")
    try:
        r = subprocess.run(DECODE_CMD, input=json.dumps(_caps(kind)).encode() + b"\n" + data,
                           capture_output=True, check=False, timeout=DECODE_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise UploadRejected(422, generic, f"the {what} took longer than {DECODE_TIMEOUT:g} "
                             "seconds to decode") from e
    except OSError as e:
        raise UploadRejected(422, generic, "the decoder could not be started "
                             f"({type(e).__name__})") from e
    head, _, body = r.stdout.partition(b"\n")
    try:
        reply = json.loads(head)
    except (ValueError, RecursionError):
        reply = None
    if not isinstance(reply, dict):
        reply = {}
    code, detail = reply.get("error"), reply.get("detail")
    if r.returncode == decode.EXIT_REFUSED and code in decode.REFUSALS:
        raise UploadRejected(decode.REFUSALS[code], code,
                             detail[:200] if isinstance(detail, str) else code)
    mime, w, h = reply.get("mime"), reply.get("width"), reply.get("height")
    if (r.returncode == 0 and mime in _MAGIC and body.startswith(_MAGIC[mime])
            and reply.get("bytes") == len(body) <= MAX_IMAGE_BYTES
            and all(type(x) is int and x > 0 for x in (w, h))):
        return body, mime, w, h
    raise UploadRejected(422, generic, f"the {what} could not be decoded (decoder exit code "
                         f"{r.returncode})")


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
    if kind == "jpeg" and (why := jpeg_structure(data)):
        raise UploadRejected(422, "jpeg_structure", why)
    if kind == "pdf" and importlib.util.find_spec("pypdfium2") is None:
        raise UploadRejected(415, "pdf_unavailable", "PDF uploads are not enabled on this "
                             "gateway (the 'pdf' extra is not installed)")
    image, mime, w, h = _decode_in_child(data, kind)
    return Prepared(image, mime, kind, len(data), hashlib.sha256(data).hexdigest(), w, h)

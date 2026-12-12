"""The decode child: an upload's pixels are decoded here and never in the gateway process.

    python -I -m ledgerline.gateway.decode < request > reply

`inputs.prepare_upload` runs this for every PNG, JPEG and PDF upload (final review C1). A
decoder has no time limit of its own: a progressive JPEG with thousands of scans decodes for
minutes, and a thread that runs it cannot be cancelled. So the child limits itself first. On
POSIX it caps its own address space and CPU time before it imports Pillow or PDFium, and the
parent kills it after inputs.DECODE_TIMEOUT seconds of wall time. Windows has no `resource`
module and relies on the wall timeout alone. Nothing touches disk: bytes in on stdin, bytes out
on stdout.

The protocol:
- request (stdin): one JSON line with the upload's kind ("png", "jpeg" or "pdf") and the
  parent's caps (`inputs._caps`), then the upload's bytes;
- success (exit 0, stdout): one JSON line {"mime", "width", "height", "bytes"}, then exactly
  "bytes" bytes: the image for the miner;
- refusal (exit EXIT_REFUSED, stdout): one JSON line {"error": code, "status": n, "detail":
  one sentence}, with a code from REFUSALS.
Anything else (a crash, a kill at a limit, a timeout, a malformed reply) is a generic 422 in the
parent: pdf_unreadable for a PDF, undecodable for an image.
"""

from __future__ import annotations

import io
import json
import sys
from typing import Any

LIMIT_AS_BYTES = 1024**3
LIMIT_CPU_SECONDS = 10
EXIT_REFUSED = 2
REFUSALS = {  # code -> HTTP status: every code the child may send
    "too_many_pixels": 413,
    "bad_aspect": 422,
    "undecodable": 422,
    "too_detailed": 413,
    "pdf_unavailable": 415,
    "pdf_unreadable": 422,
    "pdf_pages": 422,
    "pdf_page_size": 422,
}


class Refused(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code, self.detail = code, detail


def apply_limits() -> None:
    """POSIX only: cap this process's address space and CPU time. Called first, before any
    heavy import, so the limits cover Pillow and PDFium too."""
    try:
        import resource
    except ImportError:  # Windows
        return
    resource.setrlimit(resource.RLIMIT_AS, (LIMIT_AS_BYTES, LIMIT_AS_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (LIMIT_CPU_SECONDS, LIMIT_CPU_SECONDS))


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


def _shrink(im: Any, kind: str, max_side: int) -> Any:
    """Load `im` at no more than max_side on the long side, as cheaply as the format allows.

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
    if max(w, h) > max_side:
        k = max_side / max(w, h)
        if kind == "jpeg":
            im.draft("RGB", (max(1, int(w * k)), max(1, int(h * k))))
        if kind != "jpeg" and max(im.size) >= 2 * max_side:
            small = _reduce(im, max(im.size) // max_side)
            small.info = im.info
            im = small
        im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)  # in place
    im.load()
    return im


def _open_image(data: bytes, kind: str, caps: dict[str, Any]) -> Any:
    from PIL import Image

    max_pixels = caps["max_pixels"]
    try:
        im = Image.open(io.BytesIO(data), formats=["PNG" if kind == "png" else "JPEG"])
    except Image.DecompressionBombError as e:
        raise Refused("too_many_pixels", f"the image is over {max_pixels:,} pixels") from e
    w, h = im.size
    if w * h > max_pixels:  # from the header: nothing has been decoded yet
        raise Refused("too_many_pixels",
                      f"the image is {w}x{h} pixels; the limit is {max_pixels:,} pixels")
    if max(w, h) > caps["max_aspect"] * min(w, h):  # also from the header
        raise Refused("bad_aspect", f"the image is {w}x{h}; its long side may be at most "
                      f"{caps['max_aspect']} times its short side")
    return _shrink(im, kind, caps["max_side"])


def _normalise(im: Any) -> Any:
    """Upright (EXIF orientation applied), RGB on white, and no metadata carried over (im.info
    is dropped, so no EXIF, GPS or comments reach the miner). `im` is already at most max_side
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


def _encode(im: Any, prefer_png: bool, caps: dict[str, Any]) -> tuple[bytes, str]:
    max_bytes = caps["max_bytes"]
    if prefer_png:  # text stays crisp; a photo-like page may be too big and goes to JPEG
        buf = io.BytesIO()
        im.save(buf, "PNG")
        if buf.tell() <= max_bytes:
            return buf.getvalue(), "image/png"
    for q in caps["jpeg_qualities"]:
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=q)
        if buf.tell() <= max_bytes:
            return buf.getvalue(), "image/jpeg"
    raise Refused("too_detailed", f"the image does not fit the miners' {max_bytes / 2**20:g} "
                  f"MiB limit even as a JPEG at quality {caps['jpeg_qualities'][-1]}")


def decode(data: bytes, kind: str, caps: dict[str, Any]) -> tuple[bytes, str, int, int]:
    """One upload to (image bytes, mime, width, height) for the miner. Raises Refused; any
    other exception means the input could not be decoded."""
    if kind == "pdf":
        from . import pdfrender

        try:
            im = pdfrender.render(data, max_side=caps["max_side"],
                                  max_aspect=caps["max_aspect"])
        except Refused:
            raise
        except Exception as e:
            raise Refused("pdf_unreadable", "the PDF could not be rendered "
                          f"({type(e).__name__})") from e
    else:
        im = _open_image(data, kind, caps)
    im = _normalise(im)
    out, mime = _encode(im, prefer_png=kind != "jpeg", caps=caps)
    return out, mime, *im.size


def _reply(head: dict[str, Any], body: bytes = b"") -> None:
    sys.stdout.buffer.write(json.dumps(head).encode() + b"\n" + body)
    sys.stdout.buffer.flush()


def main() -> int:
    apply_limits()
    head, _, data = sys.stdin.buffer.read().partition(b"\n")
    caps = json.loads(head)
    kind = caps["kind"]
    try:
        out, mime, w, h = decode(data, kind, caps)
    except Refused as r:
        _reply({"error": r.code, "status": REFUSALS[r.code], "detail": r.detail})
        return EXIT_REFUSED
    except Exception as e:  # noqa: BLE001 - hostile input: any decoder failure is a refusal
        code, what = (("pdf_unreadable", "the PDF could not be rendered") if kind == "pdf" else
                      ("undecodable", "the file could not be decoded as an image"))
        _reply({"error": code, "status": REFUSALS[code], "detail": f"{what} ({type(e).__name__})"})
        return EXIT_REFUSED
    _reply({"mime": mime, "width": w, "height": h, "bytes": len(out)}, out)
    return 0


if __name__ == "__main__":
    # Run the module under its own name, so the Refused that pdfrender raises is this Refused.
    from ledgerline.gateway.decode import main as _main

    sys.exit(_main())

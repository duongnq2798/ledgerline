"""Render the one page of a PDF to a Pillow image. Runs only inside the decode child
(`ledgerline.gateway.decode`), never in the gateway process.

PDFium is not thread-safe and has no time or memory limit of its own; the child limits its
address space and CPU time (POSIX) before this module imports pypdfium2, and the parent kills
the child after its wall timeout. Refusals are `decode.Refused` with a pdf_* code.
"""

from __future__ import annotations

from typing import Any

from .decode import Refused

MAX_PDF_POINTS = 14_400.0  # 200 inches: PDF user units are 1/72 inch
PDF_MAX_SCALE = 300 / 72  # never render a PDF above 300 dpi


def render(data: bytes, *, max_side: int, max_aspect: int) -> Any:
    """The page as an RGB image, at most max_side pixels on its long side (and 300 dpi). A page
    whose long side is more than max_aspect times its short side is refused before rendering
    (bad_aspect, as for an image): a 14400 x 1 pt page would render to a 2048 x 1 strip."""
    try:
        import pypdfium2 as pdfium
    except ImportError as e:
        raise Refused("pdf_unavailable", "PDF uploads are not enabled on this gateway (the "
                      "'pdf' extra is not installed)") from e
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as e:
        raise Refused("pdf_unreadable", "the PDF could not be opened (damaged or "
                      "password-protected)") from e
    try:
        if len(pdf) != 1:
            raise Refused("pdf_pages", f"the PDF has {len(pdf)} pages; upload a single page")
        page = pdf[0]
        try:
            w, h = page.get_size()
            if not (0 < w <= MAX_PDF_POINTS and 0 < h <= MAX_PDF_POINTS):
                raise Refused("pdf_page_size", "the PDF page size is out of range")
            if max(w, h) > max_aspect * min(w, h):
                raise Refused("bad_aspect", f"the PDF page is {w:g}x{h:g} points; its long "
                              f"side may be at most {max_aspect} times its short side")
            bitmap = page.render(scale=min(PDF_MAX_SCALE, max_side / max(w, h)))
            try:
                return bitmap.to_pil().convert("RGB")  # a copy: the bitmap's memory is freed
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        pdf.close()

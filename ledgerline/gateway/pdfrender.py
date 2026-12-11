"""Render the one page of a PDF to a PNG, run as a child process by `inputs._render_pdf`.

    python -m ledgerline.gateway.pdfrender < upload.pdf > page.png

PDFium is not thread-safe and has no time or memory limit of its own, so the gateway never
loads it in-process. Bytes in on stdin, PNG bytes out on stdout, nothing touches disk. On a
refusal the exit code is EXIT_REFUSED and stderr is one line, "<code>\t<detail>", with a code
from REFUSALS. On POSIX the child limits its own address space and CPU time before importing
pypdfium2; Windows has no `resource` module and relies on the parent's wall timeout alone.
"""

from __future__ import annotations

import io
import sys

MAX_SIDE = 2048  # long side rendered; the validator's pages are ~1240 px wide
MAX_PDF_POINTS = 14_400.0  # 200 inches: PDF user units are 1/72 inch
PDF_MAX_SCALE = 300 / 72  # never render a PDF above 300 dpi
LIMIT_AS_BYTES = 1024**3
LIMIT_CPU_SECONDS = 10
EXIT_REFUSED = 2
REFUSALS = {  # code -> (HTTP status, code), for the parent
    "pdf_unavailable": (415, "pdf_unavailable"),
    "pdf_unreadable": (422, "pdf_unreadable"),
    "pdf_pages": (422, "pdf_pages"),
    "pdf_page_size": (422, "pdf_page_size"),
}


class Refused(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code, self.detail = code, detail


def apply_limits() -> None:
    """POSIX only: cap this process's address space and CPU time. Called first, before any
    heavy import, so the limits cover PDFium too."""
    try:
        import resource
    except ImportError:  # Windows
        return
    resource.setrlimit(resource.RLIMIT_AS, (LIMIT_AS_BYTES, LIMIT_AS_BYTES))
    resource.setrlimit(resource.RLIMIT_CPU, (LIMIT_CPU_SECONDS, LIMIT_CPU_SECONDS))


def render(data: bytes) -> bytes:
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
            bitmap = page.render(scale=min(PDF_MAX_SCALE, MAX_SIDE / max(w, h)))
            try:
                out = io.BytesIO()
                bitmap.to_pil().convert("RGB").save(out, "PNG")
                return out.getvalue()
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        pdf.close()


def main() -> int:
    apply_limits()
    data = sys.stdin.buffer.read()
    try:
        png = render(data)
    except Refused as r:
        sys.stderr.write(f"{r.code}\t{r.detail}\n")
        return EXIT_REFUSED
    sys.stdout.buffer.write(png)
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())

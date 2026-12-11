"""The print-ready PDF and the operator's one-page photo guide for a photo-anchor pool."""

from __future__ import annotations

import io

from PIL import Image

A4_PX = (2480, 3508)  # A4 at 300 dpi
MARGIN_PX = 118  # 10 mm at 300 dpi: inside every home printer's printable area
SHOTS = 3


def print_pdf(pngs: list[bytes]) -> bytes:
    """One document per A4 page, in order: each page image is centred horizontally under the
    top margin, at its own size (2x renders are 300 dpi) or shrunk to fit inside the margins.
    Nothing is printed besides the document: no page number, no id (decision P2)."""
    if not pngs:
        raise ValueError("no pages to print")
    box_w, box_h = A4_PX[0] - 2 * MARGIN_PX, A4_PX[1] - 2 * MARGIN_PX
    pages = []
    for png in pngs:
        img = Image.open(io.BytesIO(png)).convert("RGB")
        f = min(1.0, box_w / img.width, box_h / img.height)
        if f < 1.0:
            img = img.resize((max(1, round(img.width * f)), max(1, round(img.height * f))),
                             Image.LANCZOS)
        page = Image.new("RGB", A4_PX, "white")
        page.paste(img, ((A4_PX[0] - img.width) // 2, MARGIN_PX))
        pages.append(page)
    buf = io.BytesIO()
    # Pillow embeds RGB pages as JPEG; quality 95 keeps text edges clean at 300 dpi.
    pages[0].save(buf, format="PDF", save_all=True, append_images=pages[1:], resolution=300.0,
                  quality=95)
    return buf.getvalue()


def photo_guide(pool: str, n_docs: int) -> str:
    """The operator's one-page guide (English; translated for the user when handed over)."""
    return f"""# Photo guide for anchor pool {pool}

`print.pdf` has {n_docs} pages, one document each. You will take {SHOTS} photos of every page:
{SHOTS * n_docs} photos in total. Every miner on the subnet receives these photos (anyone can
run a miner), so keep anything personal out of them.

## Print
- Print `print.pdf` on A4, one side per sheet, at "Actual size" (or "Fit to page"). Colour or
  black and white both work. Check that every page came out complete and in order.

## Before you shoot
- iPhone: Settings > Camera > Formats > "Most Compatible" saves JPEG. HEIC also works.
- Put one page on a plain surface (a table, the floor). Only that page in the photo: keep the
  other pages, screens, faces, ID cards, letters and anything with your address out of frame.
- The whole page must be in the photo: all four corners visible, the page filling most of it.

## The {SHOTS} shots of each page, in this order
1. **Flat and straight on.** Phone held level above the page, even light (daylight or a ceiling
   light), no shadow on the page.
2. **At an angle, other light.** Tilt the phone about 20-30 degrees (stand to the side of the
   page) and change the light: a lamp from one side, or near a window.
3. **Hard.** Fold the page once and open it again, or let it curl, or cast a hard shadow across
   part of it (your hand or the phone). You should still be able to read it yourself.

## Order
Shoot page 1 (3 shots), then page 2, and so on, in printed order, without skipping. The
matching is automatic; the order is the backup. If a shot is blurred, retake it and delete the
blurred one, so every page ends with exactly {SHOTS} photos.

## Copy the photos to the computer
- Copy the original files into `photos/` inside this pool folder, by USB cable or a cloud drive
  set to original quality. Any file names are fine; `.jpg`, `.jpeg` and `.heic` are accepted.
- Do not send them through Zalo, Messenger, Telegram or e-mail: those shrink and recompress
  photos.
- The original files can contain your location (GPS). They stay in this private folder; the
  ingest step strips all metadata from the copies it keeps.

## Then
Say "the photos are in". The ingest step matches every photo to its page and writes
`contact.html`: open it and check that each photo sits next to the right page.
"""

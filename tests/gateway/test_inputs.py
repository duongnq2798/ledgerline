import io
import os
import struct
import subprocess
import sys
import time
import zlib

import pytest
from PIL import Image

from ledgerline.gateway import inputs
from ledgerline.gateway.inputs import (
    MAX_PIXELS,
    MAX_SIDE,
    MAX_UPLOAD_BYTES,
    UploadRejected,
    prepare_upload,
    sniff,
)
from ledgerline.protocol.models import MAX_IMAGE_BYTES

MARKER = b"LL-PRIVATE-MARKER-7f3a9c"


def png(w=400, h=300, mode="RGB", color="white", **save):
    buf = io.BytesIO()
    Image.new(mode, (w, h), color).save(buf, "PNG", **save)
    return buf.getvalue()


def jpeg(w=400, h=300, exif=None):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (200, 120, 40)).save(buf, "JPEG", quality=90,
                                                   **({"exif": exif} if exif else {}))
    return buf.getvalue()


def noise(w, h):
    return Image.frombytes("RGB", (w, h), os.urandom(w * h * 3))


def png_header_only(w, h):
    """A PNG whose IHDR claims w x h: what a decompression bomb looks like before decoding."""
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b""))
            + chunk(b"IEND", b""))


def rejected(data):
    with pytest.raises(UploadRejected) as e:
        prepare_upload(data)
    return e.value


def test_sniff_reads_magic_bytes_not_names():
    assert sniff(png()) == "png" and sniff(jpeg()) == "jpeg" and sniff(b"%PDF-1.7\n") == "pdf"
    assert sniff(b"\x00\x00\x00\x18ftypheic" + b"\x00" * 8) == "heif"
    assert sniff(b"GIF89a....") == "unknown"


def test_a_png_is_normalised_and_capped():
    p = prepare_upload(png(400, 300))
    assert (p.kind, p.mime, p.width, p.height) == ("png", "image/png", 400, 300)
    assert p.upload_bytes == len(png(400, 300)) and len(p.upload_sha256) == 64
    assert Image.open(io.BytesIO(p.image)).size == (400, 300)


def test_a_big_photo_is_scaled_to_max_side():
    buf = io.BytesIO()
    noise(3000, 1500).save(buf, "JPEG", quality=85)
    p = prepare_upload(buf.getvalue())
    assert p.mime == "image/jpeg" and max(p.width, p.height) == MAX_SIDE
    assert len(p.image) <= MAX_IMAGE_BYTES


def test_exif_never_reaches_the_miner_and_orientation_is_applied():
    exif = Image.Exif()
    exif[0x010E] = MARKER.decode()  # ImageDescription
    exif[0x0112] = 6  # Orientation: rotate 90 degrees clockwise to display
    data = jpeg(400, 300, exif=exif.tobytes())
    assert MARKER in data
    p = prepare_upload(data)
    assert MARKER not in p.image
    out = Image.open(io.BytesIO(p.image))
    assert out.size == (300, 400)  # upright
    assert not out.getexif()


def test_transparent_png_is_flattened_on_white():
    p = prepare_upload(png(10, 10, mode="RGBA", color=(0, 0, 0, 0)))
    assert Image.open(io.BytesIO(p.image)).getpixel((5, 5)) == (255, 255, 255)


@pytest.mark.parametrize("data,status,code", [
    (b"", 400, "empty"),
    (b"GIF89a" + b"\x00" * 64, 415, "unsupported_type"),
    (b"\x00\x00\x00\x18ftypheic" + b"\x00" * 64, 415, "heic"),
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * MAX_UPLOAD_BYTES, 413, "too_large"),
])
def test_type_and_size_caps(data, status, code):
    e = rejected(data)
    assert (e.status, e.code) == (status, code)


def test_pixel_cap_is_checked_from_the_header_before_decoding():
    side = int(MAX_PIXELS ** 0.5) + 100  # just over the cap: Pillow itself would decode it
    e = rejected(png_header_only(side, side))
    assert (e.status, e.code) == (413, "too_many_pixels") and f"{side}x{side}" in e.detail


def test_a_decompression_bomb_is_refused_before_decoding():
    e = rejected(png_header_only(30_000, 30_000))  # 900 MP: Pillow's own bomb error
    assert (e.status, e.code) == (413, "too_many_pixels")


def test_a_truncated_image_is_undecodable():
    data = png(400, 300, color=(1, 2, 3))
    e = rejected(data[: len(data) // 2])
    assert (e.status, e.code) == (422, "undecodable")


def test_a_page_too_big_for_png_goes_to_jpeg(monkeypatch):
    buf = io.BytesIO()
    noise(300, 300).save(buf, "PNG")
    data = buf.getvalue()
    j = io.BytesIO()
    Image.open(io.BytesIO(data)).convert("RGB").save(j, "JPEG", quality=90)
    monkeypatch.setattr(inputs, "MAX_IMAGE_BYTES", (len(data) + j.tell()) // 2)
    assert prepare_upload(data).mime == "image/jpeg"


def test_an_image_that_never_fits_is_refused(monkeypatch):
    monkeypatch.setattr(inputs, "MAX_IMAGE_BYTES", 1000)
    buf = io.BytesIO()
    noise(300, 300).save(buf, "PNG")
    e = rejected(buf.getvalue())
    assert (e.status, e.code) == (413, "too_detailed")


def _pdf(pages):
    buf = io.BytesIO()
    ims = [Image.new("RGB", (595, 842), "white") for _ in range(pages)]
    ims[0].save(buf, "PDF", save_all=True, append_images=ims[1:], resolution=72)
    return buf.getvalue()


def test_a_one_page_pdf_is_rendered():
    pytest.importorskip("pypdfium2")
    p = prepare_upload(_pdf(1))
    assert (p.kind, p.mime) == ("pdf", "image/png")
    assert max(p.width, p.height) <= MAX_SIDE and p.height > p.width


@pytest.mark.parametrize("data,code", [(_pdf(2), "pdf_pages"),
                                       (b"%PDF-1.7\nnot a pdf at all", "pdf_unreadable")])
def test_bad_pdfs_are_refused(data, code):
    pytest.importorskip("pypdfium2")
    e = rejected(data)
    assert (e.status, e.code) == (422, code)


def _pdf_page(w, h):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, "PDF", resolution=72)  # w x h points
    return buf.getvalue()


def test_a_thin_pdf_page_is_refused_before_rendering():
    pytest.importorskip("pypdfium2")
    e = rejected(_pdf_page(14400, 1))
    assert (e.status, e.code) == (422, "bad_aspect") and "14400x1" in e.detail
    p = prepare_upload(_pdf_page(1600, 200))  # 8:1 is allowed
    assert (p.kind, p.width, p.height) == ("pdf", 2048, 256)


def test_pdf_without_the_extra_is_a_clean_415(monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdfium2", None)  # import fails as if not installed
    e = rejected(_pdf(1))
    assert (e.status, e.code) == (415, "pdf_unavailable")


def test_a_thin_image_is_refused_from_the_header_before_decoding():
    e = rejected(png_header_only(8001, 1000))  # 8.001:1, and its IDAT is empty: never decoded
    assert (e.status, e.code) == (422, "bad_aspect") and "8001x1000" in e.detail


def test_an_8_to_1_image_is_allowed():
    p = prepare_upload(png(4000, 500))
    assert (p.width, p.height) == (2048, 256)


def test_a_thin_jpeg_is_shrunk_before_transposing():
    exif = Image.Exif()
    exif[0x0112] = 6  # swaps width and height once upright
    p = prepare_upload(jpeg(4000, 500, exif=exif.tobytes()))
    assert (p.width, p.height) == (256, 2048)


BAD_CHILDREN = ["import time; time.sleep(2)", "import sys; sys.exit(1)", "print('not a png')",
                # a header that lies about the bytes that follow, and an unknown refusal code
                'print(\'{"mime": "image/png", "width": 1, "height": 1, "bytes": 99}\')',
                'import sys; print(\'{"error": "made_up", "status": 200}\'); sys.exit(2)']


@pytest.mark.parametrize("script", BAD_CHILDREN)
def test_a_pdf_child_that_hangs_crashes_or_garbles_is_a_422(monkeypatch, script):
    pytest.importorskip("pypdfium2")
    monkeypatch.setattr(inputs, "DECODE_CMD", [sys.executable, "-c", script])
    monkeypatch.setattr(inputs, "DECODE_TIMEOUT", 0.5)
    e = rejected(_pdf(1))
    assert (e.status, e.code) == (422, "pdf_unreadable")


@pytest.mark.parametrize("script", BAD_CHILDREN)
def test_an_image_child_that_hangs_crashes_or_garbles_is_a_422(monkeypatch, script):
    monkeypatch.setattr(inputs, "DECODE_CMD", [sys.executable, "-c", script])
    monkeypatch.setattr(inputs, "DECODE_TIMEOUT", 0.5)
    for data in (png(), jpeg()):
        e = rejected(data)
        assert (e.status, e.code) == (422, "undecodable")


def test_the_decode_child_sets_its_limits_on_posix():
    pytest.importorskip("resource")
    code = ("import resource as r; from ledgerline.gateway import decode as d; "
            "d.apply_limits(); print(r.getrlimit(r.RLIMIT_AS)[0], r.getrlimit(r.RLIMIT_CPU)[0])")
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                         check=True).stdout.split()
    assert out == [str(1024**3), "10"]  # 1 GiB address space, 10 s CPU


def test_images_are_decoded_only_in_the_child(monkeypatch):
    """Pillow in the gateway process is never asked to open an upload (final review C1)."""
    def boom(*a, **k):
        raise AssertionError("an upload was decoded in the gateway process")

    monkeypatch.setattr(Image, "open", boom)
    p = prepare_upload(jpeg(400, 300))
    assert (p.kind, p.width, p.height) == ("jpeg", 400, 300)
    assert prepare_upload(png(40, 30)).width == 40


def progressive(w=64, h=64):
    buf = io.BytesIO()
    noise(w, h).save(buf, "JPEG", progressive=True, quality=90)
    return buf.getvalue()


def with_extra_scans(data, n):
    """The last scan of a progressive JPEG (its SOS segment and its entropy-coded data) repeated
    n more times before EOI: the shape of the many-scans decode bomb."""
    k, eoi = data.rindex(b"\xff\xda"), data.rindex(b"\xff\xd9")
    return data[:eoi] + data[k:eoi] * n + data[eoi:]


def test_a_normal_progressive_jpeg_is_accepted():
    data = progressive()
    assert 6 <= data.count(b"\xff\xda") <= inputs.MAX_JPEG_SCANS  # libjpeg's default: 10
    p = prepare_upload(data)
    assert (p.kind, p.width, p.height) == ("jpeg", 64, 64)


def test_a_jpeg_with_a_thousand_scans_is_refused_before_decoding():
    data = with_extra_scans(progressive(), 1000)
    t = time.perf_counter()
    e = rejected(data)
    assert time.perf_counter() - t < 1.0
    assert (e.status, e.code) == (422, "jpeg_structure") and "1010 scans" in e.detail


@pytest.mark.parametrize("marker", [b"\xff\xe1", b"\xff\xfe"])  # empty APP1, empty COM
def test_a_jpeg_marker_flood_is_refused_before_decoding(marker):
    d = jpeg(80, 60)
    n = (MAX_UPLOAD_BYTES - len(d) - 16) // 4
    data = d[:2] + (marker + b"\x00\x02") * n + d[2:]
    assert len(data) <= MAX_UPLOAD_BYTES
    t = time.perf_counter()
    e = rejected(data)
    assert time.perf_counter() - t < 1.0
    assert (e.status, e.code) == (422, "jpeg_structure")


def test_jpeg_fill_bytes_and_few_segments_pass_the_structure_check():
    d = jpeg(80, 60)
    padded = d[:2] + b"\xff" * 100_000 + d[2:]  # fill bytes before a marker are legal
    assert prepare_upload(padded).width == 80
    few = d[:2] + b"\xff\xfe\x00\x02" * 400 + d[2:]  # 400 empty COM segments: under the cap
    assert prepare_upload(few).width == 80


def big_png(w, h, mode="RGBA"):
    """A real w x h PNG of zeros, compressed row by row (the test never holds the bitmap)."""
    channels = {"RGB": 3, "RGBA": 4}[mode]
    z = zlib.compressobj()
    row = b"\x00" * (1 + w * channels)
    idat = b"".join(z.compress(row) for _ in range(h)) + z.flush()

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, {"RGB": 2, "RGBA": 6}[mode], 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat)
            + chunk(b"IEND", b""))


def test_a_49_megapixel_rgba_png_fits_the_childs_limits():
    """Task 1's memory ruling inside the child: a 49 MP RGBA PNG (the worst legal decode) is
    accepted under the child's 1 GiB address-space cap on POSIX."""
    p = prepare_upload(big_png(7000, 7000))
    assert (p.kind, p.width, p.height) == ("png", MAX_SIDE, MAX_SIDE)

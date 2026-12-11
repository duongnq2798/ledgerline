import pytest

from ledgerline.gateway.form import MAX_PARTS, FormError, parse_multipart

CT = "multipart/form-data; boundary=XyZ123"


def body(*parts, boundary=b"XyZ123"):
    out = b""
    for head, data in parts:
        out += b"--" + boundary + b"\r\n" + head + b"\r\n\r\n" + data + b"\r\n"
    return out + b"--" + boundary + b"--\r\n"


FILE = ((b'Content-Disposition: form-data; name="file"; filename="a.png"\r\n'
        b"Content-Type: image/png"), b"\x89PNG\r\n--XyZ12 not a boundary\r\n\x00")
SCHEMA = (b'Content-Disposition: form-data; name="schema_id"', b"receipt.v1")


def test_parses_fields_and_files_byte_exact():
    form = parse_multipart(body(SCHEMA, FILE), CT)
    assert form["schema_id"].data == b"receipt.v1" and not form["schema_id"].is_file
    assert form["file"].data == FILE[1] and form["file"].is_file


def test_quoted_boundary():
    assert parse_multipart(body(SCHEMA), 'multipart/form-data; boundary="XyZ123"')


@pytest.mark.parametrize("data,ct", [
    (body(SCHEMA), "application/x-www-form-urlencoded"),
    (body(SCHEMA), "multipart/form-data"),
    (body(SCHEMA)[:-12], CT),  # not terminated
    (b"junk" + body(SCHEMA), CT),
    (body(SCHEMA, SCHEMA), CT),  # duplicate name
    (body((b"Content-Type: text/plain", b"x")), CT),  # no name
    (body(*[(b'Content-Disposition: form-data; name="f%d"' % k, b"") for k in
            range(MAX_PARTS + 1)]), CT),
    (b"--XyZ123\r\nno header end--XyZ123--", CT),
])
def test_malformed_bodies_are_refused(data, ct):
    with pytest.raises(FormError):
        parse_multipart(data, ct)


def test_a_flood_of_tiny_parts_is_refused_without_splitting_them_all():
    import tracemalloc

    flood = b"--B\r\n" + b"\r\n--B\r\n".join([b"xx"] * 100_000) + b"\r\n--B--\r\n"
    tracemalloc.start()
    try:
        with pytest.raises(FormError, match=f"more than {MAX_PARTS} form parts"):
            parse_multipart(flood, "multipart/form-data; boundary=B")
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 3 * len(flood)  # 100,000 small bytes objects would be about 6x

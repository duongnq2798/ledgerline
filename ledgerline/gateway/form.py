"""A small multipart/form-data parser that works on bytes already in memory (G7).

Starlette's form parser (python-multipart) spools any file part over 1 MiB to a temporary
file on disk; an upload must never touch the disk, so the upload page's form is parsed here
instead. The body is read (and capped) by the caller before this runs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_PARTS = 8
# RFC 2046 boundary characters (a space is allowed inside, never last; not accepted here).
_BOUNDARY = re.compile(r"""boundary=(?:"([0-9A-Za-z'()+_,./:=?-]{1,70})"|"""
                       r"""([0-9A-Za-z'()+_,./:=?-]{1,70}))\s*(?:;|$)""")
_DISPOSITION = re.compile(rb"(?im)^content-disposition:[ \t]*form-data(.*)$")
_NAME = re.compile(rb'(?i);[ \t]*name="([^"\r\n]{1,64})"')
_FILENAME = re.compile(rb'(?i);[ \t]*filename="')


class FormError(ValueError):
    """The body is not a well-formed multipart/form-data body (HTTP 400)."""


@dataclass(frozen=True)
class Part:
    name: str
    data: bytes
    is_file: bool


def parse_multipart(body: bytes, content_type: str) -> dict[str, Part]:
    """The form's parts by name. Duplicate names, more than MAX_PARTS parts, a part without a
    form-data name, or anything malformed is a FormError."""
    if not content_type.lower().startswith("multipart/form-data"):
        raise FormError("expected a multipart/form-data body")
    m = _BOUNDARY.search(content_type)
    if m is None:
        raise FormError("the multipart boundary is missing or invalid")
    delim = b"--" + (m.group(1) or m.group(2)).encode("ascii")
    if not body.startswith(delim + b"\r\n"):
        raise FormError("the body does not start with the multipart boundary")
    end = body.find(b"\r\n" + delim + b"--")
    if end < 0:
        raise FormError("the multipart body is not terminated")
    # At most MAX_PARTS splits: a flood of tiny parts stays one remainder, not 100,000 objects.
    raw_parts = body[len(delim) + 2:end].split(b"\r\n" + delim + b"\r\n", MAX_PARTS)
    if len(raw_parts) > MAX_PARTS:
        raise FormError(f"more than {MAX_PARTS} form parts")
    out: dict[str, Part] = {}
    for raw in raw_parts:
        head, sep, data = raw.partition(b"\r\n\r\n")
        if not sep:
            raise FormError("a form part has no header block")
        disp = _DISPOSITION.search(head)
        name = _NAME.search(disp.group(1)) if disp else None
        if name is None:
            raise FormError("a form part has no form-data name")
        key = name.group(1).decode("utf-8", "replace")
        if key in out:
            raise FormError(f"the form field {key!r} appears twice")
        out[key] = Part(key, data, bool(_FILENAME.search(disp.group(1))))
    return out

"""Pure: check an uploaded profile photo before storing it."""
from __future__ import annotations

import base64
import binascii

MAX_BYTES = 300 * 1024  # the browser scales photos to 256 px first, so this is plenty

# Trust the file's own header, not the type the client claims: only these are ever served back.
_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)


def sniff(data: bytes) -> str | None:
    for magic, mime in _MAGIC:
        if data.startswith(magic):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def parse_avatar(data_url: str) -> tuple[str, bytes]:
    """'data:image/...;base64,...' -> (mime, bytes); ValueError when it isn't a small PNG, JPEG or WebP."""
    head, sep, payload = (data_url or "").partition(",")
    if not sep or not head.startswith("data:image/") or not head.endswith(";base64"):
        raise ValueError("not an image data URL")
    if len(payload) > MAX_BYTES * 4 // 3 + 4:
        raise ValueError("image too large")
    try:
        data = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("bad base64") from None
    mime = sniff(data)
    if not mime:
        raise ValueError("only PNG, JPEG or WebP")
    return mime, data

import base64

import pytest

from app.avatar import parse_avatar


def _url(data: bytes, mime="image/png") -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def test_accepts_png_jpeg_webp_by_content():
    assert parse_avatar(_url(b"\xff\xd8\xff\xe0rest", "image/png"))[0] == "image/jpeg"
    assert parse_avatar(_url(b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"))[0] == "image/webp"


@pytest.mark.parametrize("url", ["", "hello", "data:text/html;base64,PGI+", _url(b"GIF89a....", "image/gif"),
                                 "data:image/png;base64,***", _url(b"\x89PNG\r\n\x1a\n" + b"0" * 400_000)])
def test_rejects_everything_else(url):
    with pytest.raises(ValueError):
        parse_avatar(url)

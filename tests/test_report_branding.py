"""F4: report branding is checked strictly; logos are plain PNG or JPEG without metadata."""

from __future__ import annotations

import base64
import struct
import zlib

import pytest
from pydantic import ValidationError

from perfagent.analyzer.branding import (
    MAX_LOGO_BYTES,
    LogoError,
    ReportBranding,
    check_logo,
    contrast_ratio,
    load_branding,
    logo_data_url,
    logo_from_upload,
)


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def png(width=40, height=20, extra=(), first=None) -> bytes:
    raw = b"".join(b"\x00" + b"\x10\x20\x30" * width for _ in range(height))
    chunks = [
        first or chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)),
        *extra,
        chunk(b"IDAT", zlib.compress(raw)),
        chunk(b"IEND", b""),
    ]
    return b"\x89PNG\r\n\x1a\n" + b"".join(chunks)


def jpeg(width=64, height=32, exif=True) -> bytes:
    def segment(marker, body):
        return bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body

    parts = [b"\xff\xd8", segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")]
    if exif:
        parts += [segment(0xE1, b"Exif\x00\x00GPS-SECRET-LOCATION"), segment(0xFE, b"made by someone")]
    parts += [
        segment(0xC0, b"\x08" + struct.pack(">HH", height, width) + b"\x01\x01\x11\x00"),
        segment(0xDA, b"\x01\x01\x00\x00\x3f\x00"),
        b"\x12\x34\x56",
        b"\xff\xd9",
    ]
    return b"".join(parts)


def test_png_and_jpeg_are_accepted_with_their_size():
    assert check_logo(png(40, 20))[:3] == ("image/png", 40, 20)
    assert check_logo(jpeg(64, 32))[:3] == ("image/jpeg", 64, 32)


def test_metadata_is_removed_and_the_result_still_checks():
    tagged = png(extra=[chunk(b"tEXt", b"Author\x00Jane at home"), chunk(b"eXIf", b"GPS 51.5,-0.1")])
    _, _, _, cleaned = check_logo(tagged)
    assert b"Jane" not in cleaned and b"GPS" not in cleaned and check_logo(cleaned)[:3] == ("image/png", 40, 20)
    _, _, _, cleaned = check_logo(jpeg())
    assert b"GPS-SECRET" not in cleaned and b"made by" not in cleaned and b"JFIF" in cleaned
    assert check_logo(cleaned)[:3] == ("image/jpeg", 64, 32)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "PNG or JPEG"),
        (b"GIF89a" + b"\x00" * 20, "PNG or JPEG"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "PNG or JPEG"),
        (png()[:-5], "cut short"),
        (png().replace(b"IDAT", b"IDAX", 1), "damaged"),
        (png(first=chunk(b"gAMA", b"\x00\x00\xb1\x8f")), "damaged"),
        (png(extra=[chunk(b"acTL", b"\x00\x00\x00\x02\x00\x00\x00\x00")]), "Animated"),
        (b"\xff\xd8\xff\xe0\x00\x04ab\xff\xd9", "no image size"),
        (jpeg()[:-2], "cut short"),
        (png(15, 20), "16 to 2000"),
        (png(2001, 16), "16 to 2000"),
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * (MAX_LOGO_BYTES + 1), "over 100 KB"),
    ],
)
def test_other_files_are_refused_with_a_reason(data, message):
    with pytest.raises(LogoError, match=message):
        check_logo(data)


def test_accent_must_be_a_readable_hex_colour():
    assert contrast_ratio("#000000") == pytest.approx(21)
    assert ReportBranding(accent="#1F4E9C").accent == "#1f4e9c"
    assert ReportBranding(accent="").accent == ""
    for bad in ("#ffff00", "#fff", "red", "#1f4e9c;}body{display:none", "url(x)"):
        with pytest.raises(ValidationError):
            ReportBranding(accent=bad)


def test_text_is_cleaned_and_capped():
    branding = ReportBranding(company_name="  Acme\n\tQA  ", footer="Line one\r\nline two")
    assert branding.company_name == "Acme QA" and branding.footer == "Line one line two"
    with pytest.raises(ValidationError):
        ReportBranding(company_name="x" * 81)
    with pytest.raises(ValidationError):
        ReportBranding(unknown="x")


def test_logo_data_url_comes_only_from_checked_bytes():
    branding = ReportBranding(company_name="Acme", logo=logo_from_upload(png()))
    assert logo_data_url(branding).startswith("data:image/png;base64,iVBORw0KGgo")
    tampered = branding.model_copy(
        update={"logo": branding.logo.model_copy(update={"data": base64.b64encode(b"<svg/>").decode()})}
    )
    assert logo_data_url(tampered) == ""
    assert logo_data_url(None) == "" and logo_data_url(ReportBranding()) == ""


def test_stored_branding_loads_only_when_valid_and_not_empty():
    assert load_branding(None) is None and load_branding({}) is None
    assert load_branding({"company_name": ""}) is None
    assert load_branding({"accent": "#ffff00"}) is None
    assert load_branding({"company_name": "Acme"}).company_name == "Acme"

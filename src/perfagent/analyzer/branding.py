"""Report branding for client reports (F4): a project's name, colour and logo, checked strictly.

The logo is PNG or JPEG only (SVG can carry script). It is checked by hand, without an image
library: structure, size and dimensions. Metadata (EXIF, GPS, text chunks) is removed before it
is stored. It is only ever shown as a data URL built from these checked bytes.
"""

from __future__ import annotations

import base64
import re
import struct
import zlib
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

MAX_LOGO_BYTES = 100_000
MIN_SIDE, MAX_SIDE = 16, 2000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# PNG chunks that carry text, EXIF or times: dropped. Everything else is kept as it was.
PNG_DROP = {b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"tIME"}
JPEG_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
DEFAULT_ACCENT = "#1b2a4a"


class LogoError(ValueError):
    """A logo that is not a plain PNG or JPEG within the limits."""


def _clean(value) -> str:
    if value is None:
        return ""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", str(value))
    return re.sub(r"\s+", " ", text).strip()


def _text(limit: int):
    return Annotated[str, BeforeValidator(_clean), Field(max_length=limit)]


def _channel(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def contrast_ratio(hex_colour: str, background: str = "#ffffff") -> float:
    """WCAG contrast ratio between two #rrggbb colours."""

    def luminance(colour: str) -> float:
        r, g, b = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
        return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)

    a, b = sorted((luminance(hex_colour), luminance(background)), reverse=True)
    return (a + 0.05) / (b + 0.05)


class Logo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str = Field(pattern=r"^image/(png|jpeg)$")
    data: str = Field(max_length=MAX_LOGO_BYTES * 4 // 3 + 8)
    width: int = Field(ge=MIN_SIDE, le=MAX_SIDE)
    height: int = Field(ge=MIN_SIDE, le=MAX_SIDE)


class ReportBranding(BaseModel):
    """What a project's client reports show. Every field is optional."""

    model_config = ConfigDict(extra="forbid")

    company_name: _text(80) = ""
    prepared_by: _text(80) = ""
    client_name: _text(80) = ""
    footer: _text(200) = ""
    accent: str = ""
    logo: Logo | None = None

    @field_validator("accent")
    @classmethod
    def readable_accent(cls, value):
        value = (value or "").strip()
        if not value:
            return ""
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("Use a colour like #1f4e9c.")
        if contrast_ratio(value) < 4.5:
            raise ValueError("Pick a darker colour so text stays readable.")
        return value.lower()

    def is_empty(self) -> bool:
        return self == ReportBranding()


def _png(data: bytes) -> tuple[int, int, bytes]:
    position, kept, width = len(PNG_SIGNATURE), [PNG_SIGNATURE], None
    seen_end = False
    while position < len(data):
        if position + 12 > len(data):
            raise LogoError("The PNG file is cut short.")
        (length,) = struct.unpack(">I", data[position : position + 4])
        kind = data[position + 4 : position + 8]
        end = position + 12 + length
        if end > len(data):
            raise LogoError("The PNG file is cut short.")
        body = data[position + 8 : position + 8 + length]
        (crc,) = struct.unpack(">I", data[end - 4 : end])
        if zlib.crc32(kind + body) & 0xFFFFFFFF != crc:
            raise LogoError("The PNG file is damaged.")
        if width is None:
            if kind != b"IHDR" or length != 13:
                raise LogoError("The PNG file is damaged.")
            width, height = struct.unpack(">II", body[:8])
        if kind == b"acTL":
            raise LogoError("Animated images are not accepted. Save the logo as a still PNG or JPEG.")
        if kind not in PNG_DROP:
            kept.append(data[position:end])
        position = end
        if kind == b"IEND":
            seen_end = True
            break
    if width is None or not seen_end:
        raise LogoError("The PNG file is cut short.")
    return width, height, b"".join(kept)


def _jpeg(data: bytes) -> tuple[int, int, bytes]:
    if not data.endswith(b"\xff\xd9"):
        raise LogoError("The JPEG file is cut short.")
    position, kept, size = 2, [data[:2]], None
    while position < len(data):
        if data[position] != 0xFF:
            raise LogoError("The JPEG file is damaged.")
        marker = data[position + 1] if position + 1 < len(data) else None
        if marker is None:
            raise LogoError("The JPEG file is cut short.")
        if marker == 0xFF:  # fill byte
            position += 1
            continue
        if marker == 0xD9:  # end of image before any picture data
            break
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            kept.append(data[position : position + 2])
            position += 2
            continue
        if position + 4 > len(data):
            raise LogoError("The JPEG file is cut short.")
        (length,) = struct.unpack(">H", data[position + 2 : position + 4])
        end = position + 2 + length
        if length < 2 or end > len(data):
            raise LogoError("The JPEG file is cut short.")
        if marker in JPEG_SOF and size is None:
            if length < 7:
                raise LogoError("The JPEG file is damaged.")
            height, width = struct.unpack(">HH", data[position + 5 : position + 9])
            size = (width, height)
        if marker == 0xDA:  # start of scan: the rest is image data up to the end marker
            kept.append(data[position:])
            break
        # APP1..APP15 (EXIF, XMP, GPS ...) and comments are dropped; APP0 (JFIF) is kept.
        if not (0xE1 <= marker <= 0xEF or marker == 0xFE):
            kept.append(data[position:end])
        position = end
    if size is None:
        raise LogoError("The JPEG file has no image size.")
    return size[0], size[1], b"".join(kept)


def check_logo(data: bytes) -> tuple[str, int, int, bytes]:
    """(mime type, width, height, bytes without metadata). Raises LogoError with a plain reason."""
    if len(data) > MAX_LOGO_BYTES:
        raise LogoError(f"The logo is over {MAX_LOGO_BYTES // 1000} KB. Save a smaller PNG or JPEG.")
    if data.startswith(PNG_SIGNATURE):
        mime, (width, height, cleaned) = "image/png", _png(data)
    elif data.startswith(b"\xff\xd8\xff"):
        mime, (width, height, cleaned) = "image/jpeg", _jpeg(data)
    else:
        raise LogoError("Save the logo as PNG or JPEG.")
    if not (MIN_SIDE <= width <= MAX_SIDE and MIN_SIDE <= height <= MAX_SIDE):
        raise LogoError(f"The logo must be {MIN_SIDE} to {MAX_SIDE} pixels on each side.")
    return mime, width, height, cleaned


def logo_from_upload(data: bytes) -> Logo:
    mime, width, height, cleaned = check_logo(data)
    return Logo(type=mime, data=base64.b64encode(cleaned).decode(), width=width, height=height)


def logo_data_url(branding: ReportBranding | None) -> str:
    """data: URL of the stored logo, checked again so nothing unchecked reaches a page."""
    if branding is None or branding.logo is None:
        return ""
    try:
        mime, *_ = check_logo(base64.b64decode(branding.logo.data, validate=True))
    except (LogoError, ValueError):
        return ""
    return f"data:{mime};base64,{branding.logo.data}"


def accent(branding: ReportBranding | None) -> str:
    return (branding.accent if branding and branding.accent else "") or DEFAULT_ACCENT


def load_branding(raw) -> ReportBranding | None:
    """Stored branding, or None when there is none or it no longer passes the checks."""
    if not raw:
        return None
    try:
        branding = ReportBranding.model_validate(raw)
    except ValueError:
        return None
    return None if branding.is_empty() else branding

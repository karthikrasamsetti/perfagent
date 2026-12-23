"""Where the secret store's keys come from.

``PERFAGENT_SECRET_KEYS`` holds comma-separated base64 32-byte keys. The first encrypts new
values; every key decrypts, so rotating means putting a new key first and keeping the old
one until every value has been saved again.

Without it, a local workspace uses ``<PERFAGENT_HOME or ~/.perfagent>/secret.key``, made on
first use (see keyfile.py). A hosted (managed) workspace never falls back to that file: the
store is off (routes answer 503, runs that need a secret are refused) and the app still starts.
"""

from __future__ import annotations

import base64
import binascii
import os
from pathlib import Path

KEY_BYTES = 32
KEY_FILE = "secret.key"
UNAVAILABLE_MANAGED = (
    "The secret store is off: this hosted workspace has no PERFAGENT_SECRET_KEYS. Ask the operator to set it."
)
UNAVAILABLE_INVALID = "The secret store is off: PERFAGENT_SECRET_KEYS must be base64 keys of 32 bytes, comma-separated."
UNAVAILABLE_FILE = "The secret store is off: PerfAgent could not open its private key file."


class KeysUnavailable(Exception):
    """The store has no usable key. The message is safe to show; it never holds key material."""


def _settings():
    from perfagent import config  # read through the module, so tests can swap settings

    return config.get_settings()


def _decode(text: str) -> bytes:
    cleaned = text.strip().replace("-", "+").replace("_", "/")
    try:
        material = base64.b64decode(cleaned, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("not base64") from error
    if len(material) != KEY_BYTES:
        raise ValueError("wrong length")
    return material


def generate_key_text() -> bytes:
    """A new key as the key file stores it: base64 of 32 random bytes."""
    return base64.b64encode(os.urandom(KEY_BYTES))


def check_key_text(data: bytes) -> bytes:
    try:
        return _decode(data.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as error:
        raise ValueError("The key file does not hold a 32-byte base64 key.") from error


def key_path() -> Path:
    home = (_settings().perfagent_home or "").strip()
    return (Path(home).expanduser() if home else Path.home() / ".perfagent") / KEY_FILE


def _configured() -> str:
    return _settings().perfagent_secret_keys.get_secret_value().strip()


def _managed() -> bool:
    return _settings().perfagent_access_mode == "managed"


def load_keys() -> list[bytes]:
    """Every key, the encrypting one first. Raises ``KeysUnavailable``."""
    from perfagent.secret_store import keyfile

    configured = _configured()
    if configured:
        try:
            return [_decode(item) for item in configured.split(",")]
        except ValueError:
            raise KeysUnavailable(UNAVAILABLE_INVALID) from None
    if _managed():
        raise KeysUnavailable(UNAVAILABLE_MANAGED)
    try:
        return [check_key_text(keyfile.load_or_create(key_path(), generate_key_text, check_key_text))]
    except (OSError, ValueError):
        raise KeysUnavailable(UNAVAILABLE_FILE) from None


def ready() -> bool:
    """Whether values can be stored, without creating the local key file."""
    if _configured():
        try:
            [_decode(item) for item in _configured().split(",")]
        except ValueError:
            return False
        return True
    return not _managed()


def unavailable_reason() -> str:
    if _configured():
        return "" if ready() else UNAVAILABLE_INVALID
    return UNAVAILABLE_MANAGED if _managed() else ""

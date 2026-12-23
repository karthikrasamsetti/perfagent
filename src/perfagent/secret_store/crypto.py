"""AES-GCM sealing of secret values.

Each value is sealed with a fresh 12-byte nonce and associated data
``v1|org_id|project_id|environment_id|purpose|name``, so ciphertext copied to another
organization, project, environment, purpose or name does not open. The stored text is
``base64(nonce || ciphertext)``; ``key_id`` is the first 8 hex characters of the key's sha256
and says which key opens it.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12
VERSION = "v1"


class SecretUnreadable(Exception):
    """The value cannot be opened: its key is missing, or it was changed or moved."""


def key_id(material: bytes) -> str:
    return hashlib.sha256(material).hexdigest()[:8]


def associated_data(org_id: str, project_id: str, environment_id: str, purpose: str, name: str) -> bytes:
    parts = (org_id, project_id, environment_id, purpose, name)
    if any("|" in part for part in parts):
        raise ValueError("Secret scope fields cannot contain '|'.")
    return "|".join((VERSION, *parts)).encode()


def encrypt(
    value: str, keys: list[bytes], *, org_id: str, project_id: str, environment_id: str, purpose: str, name: str
) -> tuple[str, str]:
    """(sealed text, key id), sealed with the first key."""
    material = keys[0]
    nonce = os.urandom(NONCE_BYTES)
    sealed = AESGCM(material).encrypt(
        nonce, value.encode(), associated_data(org_id, project_id, environment_id, purpose, name)
    )
    return base64.b64encode(nonce + sealed).decode("ascii"), key_id(material)


def decrypt(
    sealed: str,
    sealed_key_id: str,
    keys: list[bytes],
    *,
    org_id: str,
    project_id: str,
    environment_id: str,
    purpose: str,
    name: str,
) -> str:
    """The value. Raises ``SecretUnreadable``, never with the value or key in the message."""
    material = next((k for k in keys if key_id(k) == sealed_key_id), None)
    if material is None:
        raise SecretUnreadable("The key that sealed this secret is not configured.")
    try:
        raw = base64.b64decode(sealed, validate=True)
        if len(raw) <= NONCE_BYTES:
            raise ValueError
        opened = AESGCM(material).decrypt(
            raw[:NONCE_BYTES], raw[NONCE_BYTES:], associated_data(org_id, project_id, environment_id, purpose, name)
        )
        return opened.decode()
    except (InvalidTag, binascii.Error, ValueError):
        raise SecretUnreadable("This secret cannot be opened. Set it again.") from None

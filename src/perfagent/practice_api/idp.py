"""Practice sign-in hurdles (F6): one-time codes, a small identity provider, and bot protection.

Pure helpers; the routes live in app.py beside the shop's own sign-in. Everything here is for
the local practice shop only: the TOTP seed is published on purpose, and the bot answers only
imitate what Cloudflare, Akamai and AWS WAF send, so PerfAgent's detection has a target.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time

# Published in docs/guides/practice-api.md. Practice only: never use a known seed on a real account.
PRACTICE_TOTP_SEED = "JBSWY3DPEHPK3PXP"
MFA_ACCOUNTS = 20  # mfa001..mfa020@practice.test
TOTP_PERIOD = 30
TOTP_DIGITS = 6
# A public client for the practice identity provider (authorization code with PKCE, or password grant).
SPA_CLIENT_ID = "practice-spa"

BOT_MODES = ("off", "cloudflare", "akamai", "aws_waf", "rate")
# Never blocked, so tests can always switch the mode off and read the counts.
BOT_EXEMPT = ("/practice/", "/health", "/idp/", "/openapi", "/docs", "/oauth/")


def mfa_email(n: int) -> str:
    return f"mfa{n:03d}@practice.test"


def totp(seed_b32: str, at: float | None = None, *, digits: int = TOTP_DIGITS, period: int = TOTP_PERIOD) -> str:
    """RFC 6238 code (HMAC-SHA1) for a base32 seed at a time."""
    key = base64.b32decode(seed_b32.upper() + "=" * (-len(seed_b32) % 8))
    counter = int((time.time() if at is None else at) // period)
    return hotp(key, counter, digits)


def hotp(key: bytes, counter: int, digits: int = TOTP_DIGITS) -> str:
    """RFC 4226: HMAC-SHA1 of the counter, dynamically truncated."""
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    code = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code % 10**digits).zfill(digits)


def totp_step(seed_b32: str, code: str, at: float | None = None, *, window: int = 1) -> int | None:
    """The time step a code belongs to (allowing one step of clock drift either way), or None."""
    now = time.time() if at is None else at
    key = base64.b32decode(seed_b32.upper() + "=" * (-len(seed_b32) % 8))
    current = int(now // TOTP_PERIOD)
    for step in range(current - window, current + window + 1):
        if hmac.compare_digest(hotp(key, step).encode(), code.strip().encode()):
            return step
    return None


def pkce_matches(verifier: str, challenge: str) -> bool:
    """S256: the challenge is base64url(sha256(verifier)) without padding."""
    digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return hmac.compare_digest(digest.encode(), challenge.encode())


def local_redirect(uri: str) -> bool:
    """The practice identity provider only sends codes back to this machine."""
    return uri.startswith(("http://localhost:", "http://127.0.0.1:", "http://localhost/", "http://127.0.0.1/"))


def bot_block(mode: str) -> tuple[int, dict[str, str], str]:
    """Status, headers and body that imitate a vendor's challenge or block page."""
    ray = secrets.token_hex(8)
    if mode == "cloudflare":
        return (
            403,
            {"server": "cloudflare", "cf-ray": f"{ray}-LHR", "cf-mitigated": "challenge", "content-type": "text/html"},
            "<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>"
            "<div id='challenge-platform'>Checking your browser before accessing the site.</div></body></html>",
        )
    if mode == "akamai":
        return (
            403,
            {"server": "AkamaiGHost", "content-type": "text/html"},
            "<HTML><HEAD><TITLE>Access Denied</TITLE></HEAD><BODY><H1>Access Denied</H1>"
            f"You don't have permission to access this page.<P>Reference #18.{ray}</BODY></HTML>",
        )
    if mode == "aws_waf":
        return (
            405,
            {"x-amzn-waf-action": "captcha", "content-type": "text/html"},
            "<!DOCTYPE html><html><head><title>Human Verification</title></head><body>"
            "<div id='captcha-container'>Let's confirm you are human.</div></body></html>",
        )
    return (429, {"retry-after": "1", "content-type": "application/json"}, '{"detail": "Too many requests."}')

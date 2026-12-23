"""Redaction engine — scrubs sensitive data before it reaches the LLM.

Two kinds of masking:
  - ONE-WAY (secret): truly sensitive values (API keys, tokens, card numbers,
    passwords, emails, query-string secrets) are replaced with a fixed placeholder
    and NEVER restored. The LLM never sees them and neither does anything downstream.
  - REVERSIBLE (identifier): non-sensitive-but-private identifiers (any hostname in a
    URL, internal hostnames, private IPs) are replaced with stable placeholders that
    CAN be mapped back after the LLM responds, so reports read naturally.

The deterministic core keeps the real data; the LLM only ever sees redacted text.
URL paths ARE sent to the LLM (it needs them to plan journeys); hosts are masked and
query-string secrets are stripped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# ---- detectors -------------------------------------------------------------

# Known credential formats, caught wherever they appear.
_AWS_KEY_ID = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
_GITHUB_TOKEN = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")
_SLACK_TOKEN = re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b")
_GOOGLE_KEY = re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")
_STRIPE_KEY = re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{10,}\b")
_PEM_BLOCK = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)",
    re.DOTALL,
)
# A Bearer credential anywhere, including the short and base64 forms.
_BEARER = re.compile(r"(?i)\b(bearer\s+)([A-Za-z0-9._~+/=-]{6,})")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")
_PHONE = re.compile(r"(?<![\w+])\+\d{1,3}[ .-]?(?:\(?\d{1,4}\)?[ .-]?){2,5}\d{2,4}\b")

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\b")
_APIKEY = re.compile(r"\b(?:sk-|pk-|rk-|api[_-]?key[_-]?|bearer\s+)[A-Za-z0-9_\-]{16,}\b", re.IGNORECASE)
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

# ${field} template placeholders — references filled from a data file, not secrets.
_PLACEHOLDER = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}")
# A secret reference (F8): ${secret:NAME} or ${env:PERF_FILL_NAME}. Only the name is in it, so it
# is kept, never rewritten: "API_KEY_FOR_PAYMENTS_PROD" would otherwise look like an API key.
_REFERENCE = re.compile(r"\$\{(?:secret|env):[A-Z0-9_]+\}")
_EXACT_REFERENCE = re.compile(r"^\$\{(secret|env):[A-Z0-9_]+\}$")
_SHIELDED = re.compile(_PLACEHOLDER.pattern + "|" + _REFERENCE.pattern)


def is_reference(value) -> bool:
    """True when a value is exactly one ${secret:NAME} or ${env:NAME} reference."""
    return isinstance(value, str) and _EXACT_REFERENCE.match(value.strip()) is not None


# Any URL — we mask the HOST (reversible) and strip query-string secrets.
# Optional "user:password@" before the host is caught separately and removed one-way.
_URL = re.compile(
    r"\bhttps?://(?:([^\s/@\"'<>]+)@)?([A-Za-z0-9.\-:]+)(/[^\s\"'<>]*)?",
    re.IGNORECASE,
)

# Internal hostnames / private IPs that may appear OUTSIDE a URL (bare).
_INTERNAL_HOST = re.compile(r"\b(?:[a-z0-9-]+\.)+(?:internal|local|corp|intra|svc)\b", re.IGNORECASE)
_PRIVATE_IP = re.compile(
    r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}"
    r"|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"
)

# Secrets inside a URL query string, e.g. ?token=abc&api_key=xyz
_QUERY_SECRET = re.compile(
    r"([?&](?:token|access_token|refresh_token|api[_-]?key|key|secret|"
    r"client_secret|password|pwd|auth|sig|signature|session)"
    r"=)([^&\s\"'<>]+)",
    re.IGNORECASE,
)

# Authorization schemes often prefix the credential with a separate word.
_AUTH_HEADER = re.compile(
    r"(?i)(\b(?:proxy-)?authorization[\"']?\s*[:=]\s*[\"']?"
    r"(?:basic|bearer|token|digest)\s+)([^\s\"',;]+)"
)

# Inline "key = value", "key: value" and JSON "key": "value" pairs whose key names a
# secret (see is_secret_key). Handles plain, quoted and escaped-JSON (\\"key\\":\\"v\\")
# forms, the last being how HAR files carry request bodies.
_INLINE_SECRET = re.compile(
    r'(?P<prefix>(?:\\?["\'])?(?P<key>[A-Za-z][A-Za-z0-9_.-]*)(?:\\?["\'])?\s*[=:]\s*)'
    r'(?P<value>\\"(?:[^"\\]|\\[^"])*\\"|"(?:[^"\\]|\\.)*"|\'[^\']*\'|[^\s,;&}\]"\'\\]+)'
)

# HAR and Postman items: {"name": "Cookie", "value": "..."} and {"key": "token", "value": "..."}.
_NAME_VALUE = re.compile(
    r'(?P<prefix>"(?:name|key)"\s*:\s*"(?P<key>[^"]{1,80})"\s*,\s*"value"\s*:\s*)'
    r'(?P<value>"(?:[^"\\]|\\.)*")'
)

# A whole Cookie or Set-Cookie header value, every cookie in it.
_COOKIE_HEADER = re.compile(r'(?i)(\b(?:set-)?cookie["\']?\s*[:=]\s*)("[^"]*"|\'[^\']*\'|[^\r\n"\']+)')

# Detectors applied after URL handling. (name, pattern, mode)
_DETECTORS: list[tuple[str, re.Pattern, str]] = [
    ("PRIVATE_KEY", _PEM_BLOCK, "secret"),
    ("AWS_KEY", _AWS_KEY_ID, "secret"),
    ("GITHUB_TOKEN", _GITHUB_TOKEN, "secret"),
    ("SLACK_TOKEN", _SLACK_TOKEN, "secret"),
    ("GOOGLE_KEY", _GOOGLE_KEY, "secret"),
    ("STRIPE_KEY", _STRIPE_KEY, "secret"),
    ("JWT", _JWT, "secret"),
    ("APIKEY", _APIKEY, "secret"),
    ("EMAIL", _EMAIL, "secret"),
    ("SSN", _SSN, "secret"),
    ("CARD", _CARD, "secret"),
    ("IBAN", _IBAN, "secret"),
    ("PHONE", _PHONE, "secret"),
    ("HOST", _INTERNAL_HOST, "identifier"),
    ("PRIVATE_IP", _PRIVATE_IP, "identifier"),
]

# Field names whose *values* are always secret regardless of content.
_SECRET_KEYS = {
    "password",
    "passwd",
    "pwd",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "api_key",
    "apikey",
    "authorization",
    "auth",
    "client_secret",
    "private_key",
    "session",
    "cookie",
}


# Words that make a field name secret wherever they appear in it, so "user_password",
# "newPassword", "X-Session-Id" and "csrf_token" all count. Split on _ - . and case.
_SECRET_WORDS = {
    "password",
    "passwd",
    "pwd",
    "passcode",
    "passphrase",
    "secret",
    "token",
    "apikey",
    "authorization",
    "auth",
    "cookie",
    "session",
    "sessionid",
    "sessid",
    "sid",
    "csrf",
    "xsrf",
    "otp",
    "pin",
    "cvv",
    "cvc",
    "ssn",
    "credential",
    "credentials",
    "signature",
    "privatekey",
}
_SECRET_PAIRS = {("api", "key"), ("private", "key"), ("access", "key"), ("secret", "key"), ("client", "secret")}
_WORD_SPLIT = re.compile(r"[_\-.\s]+|(?<=[a-z0-9])(?=[A-Z])")


# A name ending in one of these describes a secret rather than holding it
# ("token_url", "session_count", "password_field"), so its value stays.
_NOT_SECRET_TAILS = {
    "url",
    "uri",
    "path",
    "endpoint",
    "type",
    "name",
    "count",
    "ttl",
    "expiry",
    "expires",
    "expiration",
    "length",
    "header",
    "field",
    "var",
    "mode",
    "format",
    "location",
    "policy",
    "rule",
}


def is_secret_key(key: str) -> bool:
    """True when a field or header name says its value is a secret."""
    if key.lower() in _SECRET_KEYS:
        return True
    words = [w.lower() for w in _WORD_SPLIT.split(key) if w]
    if len(words) > 1 and words[-1] in _NOT_SECRET_TAILS:
        return False
    if any(w in _SECRET_WORDS for w in words):
        return True
    return any(pair in _SECRET_PAIRS for pair in zip(words, words[1:], strict=False))


@dataclass
class RedactionResult:
    text: str
    mapping: dict[str, str] = field(default_factory=dict)
    counts: dict[str, int] = field(default_factory=dict)


def _luhn_ok(digits: str) -> bool:
    nums = [int(c) for c in digits if c.isdigit()]
    if not (13 <= len(nums) <= 19):
        return False
    total, parity = 0, len(nums) % 2
    for i, n in enumerate(nums):
        if i % 2 == parity:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def redact_text(
    text: str,
    counts: dict[str, int] | None = None,
    mapping: dict[str, str] | None = None,
    *,
    identifiers: bool = True,
) -> str:
    """Redact a single string. Mutates the shared counts/mapping if provided.

    ${field} template placeholders are NOT secrets — they are references filled from
    a data file at run time. We shield them from redaction so e.g. "${password}"
    survives instead of being masked as if it were a real password.
    """
    if counts is None:
        counts = {}
    if mapping is None:
        mapping = {}
    id_index: dict[str, str] = {v: k for k, v in mapping.items()}

    # Shield ${field} placeholders behind sentinels before any detector runs,
    # then restore them at the end. They contain no real data.
    _shield: dict[str, str] = {}

    def _shield_repl(m: re.Match) -> str:
        # References get their own marker so the Authorization rule below can keep them.
        kind = "PHR" if _REFERENCE.fullmatch(m.group(0)) else "PH"
        token = f"\x00{kind}{len(_shield)}\x00"
        _shield[token] = m.group(0)
        return token

    text = _SHIELDED.sub(_shield_repl, text)

    def _host_placeholder(host: str) -> str:
        # strip any :port for the mapping key, keep it on the placeholder output
        if host in id_index:
            return id_index[host]
        n = len([k for k in mapping if k.startswith("<HOST_")]) + 1
        placeholder = f"<HOST_{n}>"
        mapping[placeholder] = host
        id_index[host] = placeholder
        return placeholder

    def _count(name: str) -> None:
        counts[name] = counts.get(name, 0) + 1

    def _cookie_repl(m: re.Match) -> str:
        if "\x00PH" in m.group(2):
            return m.group(0)
        _count("COOKIE")
        return f"{m.group(1)}<COOKIE_REDACTED>"

    text = _COOKIE_HEADER.sub(_cookie_repl, text)
    text = _AUTH_HEADER.sub(lambda m: m.group(0) if "\x00PHR" in m.group(2) else m.group(1) + "<AUTH_REDACTED>", text)

    def _bearer_repl(m: re.Match) -> str:
        if m.group(2) == "<AUTH_REDACTED" or m.group(2).startswith("<"):
            return m.group(0)
        _count("BEARER")
        return f"{m.group(1)}<AUTH_REDACTED>"

    text = _BEARER.sub(_bearer_repl, text)

    def _name_value_repl(m: re.Match) -> str:
        if not is_secret_key(m.group("key")) or "\x00PH" in m.group("value"):
            return m.group(0)
        _count("FIELD")
        return f'{m.group("prefix")}"<FIELD_REDACTED>"'

    text = _NAME_VALUE.sub(_name_value_repl, text)

    # 0. Strip secrets inside URL query strings first (one-way).
    def _query_repl(m: re.Match) -> str:
        counts["QUERY_SECRET"] = counts.get("QUERY_SECRET", 0) + 1
        return f"{m.group(1)}<QUERY_SECRET_REDACTED>"

    text = _QUERY_SECRET.sub(_query_repl, text)

    # 1. Mask the HOST of every URL (reversible), keep scheme + path.
    def _url_repl(m: re.Match) -> str:
        userinfo, host, path = m.group(1), m.group(2), m.group(3) or ""
        counts["URL_HOST"] = counts.get("URL_HOST", 0) + 1
        scheme = m.group(0).split("://", 1)[0]
        login = ""
        if userinfo:
            # A "user:password@" part is a credential: removed, never restored.
            _count("URL_USERINFO")
            login = "<USERINFO_REDACTED>@"
        return f"{scheme}://{login}{_host_placeholder(host)}{path}"

    def _userinfo_only(m: re.Match) -> str:
        if not m.group(1):
            return m.group(0)
        _count("URL_USERINFO")
        scheme = m.group(0).split("://", 1)[0]
        return f"{scheme}://<USERINFO_REDACTED>@{m.group(2)}{m.group(3) or ''}"

    text = _URL.sub(_url_repl if identifiers else _userinfo_only, text)

    # 2. Inline "secret_key = value" pairs — keep the key, redact the value.
    #    But if the value is a shielded ${placeholder}, leave it alone.
    def _inline_repl(m: re.Match) -> str:
        full = m.group(0)
        value = m.group("value")
        if not is_secret_key(m.group("key")):
            return full
        if value.lower() in ("basic", "bearer", "token", "digest"):
            return full  # the scheme word; the credential after it is handled above
        # A shielded ${placeholder} or a value an earlier rule already removed.
        if "\x00PH" in value or re.fullmatch(r'\\?["\']?<[A-Z_]+(?:_REDACTED|_\d+)>\\?["\']?', value):
            return full
        counts["INLINE_SECRET"] = counts.get("INLINE_SECRET", 0) + 1
        if value.startswith('\\"'):
            return f'{m.group("prefix")}\\"<FIELD_REDACTED>\\"'
        if value[:1] in "\"'":
            return f"{m.group('prefix')}{value[0]}<FIELD_REDACTED>{value[0]}"
        return f"{m.group('prefix')}<FIELD_REDACTED>"

    text = _INLINE_SECRET.sub(_inline_repl, text)

    # 3. Remaining detectors (bare emails, tokens, cards, bare internal hosts, IPs).
    def _sub(name: str, mode: str):
        def repl(m: re.Match) -> str:
            val = m.group(0)
            if name == "CARD" and not _luhn_ok(val):
                return val
            counts[name] = counts.get(name, 0) + 1
            if mode == "secret":
                return f"<{name}_REDACTED>"
            if val in id_index:
                return id_index[val]
            placeholder = f"<{name}_{len([k for k in mapping if k.startswith('<' + name)]) + 1}>"
            mapping[placeholder] = val
            id_index[val] = placeholder
            return placeholder

        return repl

    for name, pattern, mode in _DETECTORS:
        if mode == "identifier" and not identifiers:
            continue
        text = pattern.sub(_sub(name, mode), text)

    # Restore the shielded ${field} placeholders.
    for token, original in _shield.items():
        text = text.replace(token, original)
    return text


def redact_value(value, counts: dict[str, int], mapping: dict[str, str], key: str | None = None):
    """Recursively redact a JSON-like value (dict/list/str/other)."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            # A ${field} placeholder value is a template reference, not a secret —
            # leave it untouched even if the key name looks sensitive.
            is_placeholder = isinstance(v, str) and (_PLACEHOLDER.fullmatch(v.strip()) is not None or is_reference(v))
            if isinstance(k, str) and is_secret_key(k) and isinstance(v, (str, int, float)) and not is_placeholder:
                counts["FIELD"] = counts.get("FIELD", 0) + 1
                out[k] = "<FIELD_REDACTED>"
            else:
                out[k] = redact_value(v, counts, mapping, key=k)
        return out
    if isinstance(value, list):
        return [redact_value(v, counts, mapping) for v in value]
    if isinstance(value, str):
        return redact_text(value, counts, mapping)
    return value


def redact(obj) -> RedactionResult:
    """Redact a string or JSON-like object. Returns redacted copy + reversible map."""
    counts: dict[str, int] = {}
    mapping: dict[str, str] = {}
    if isinstance(obj, str):
        red = redact_text(obj, counts, mapping)
    else:
        red = redact_value(obj, counts, mapping)
    return RedactionResult(text=red, mapping=mapping, counts=counts)


_CREDENTIAL_FORMATS = (_PEM_BLOCK, _AWS_KEY_ID, _GITHUB_TOKEN, _SLACK_TOKEN, _GOOGLE_KEY, _STRIPE_KEY, _JWT)


def remove_credentials(text: str, replacement: str = "[removed]") -> str:
    """Remove credentials from free text, one-way, and leave everything else as it is.

    Unlike redact_text this keeps emails, hosts and numbers, so saved data stays readable:
    only Authorization, Cookie and Bearer values, secret query parameters, URL logins and
    known key formats (AWS, GitHub, Slack, Google, Stripe, JWT, private keys) go. Secret references
    (${secret:NAME}) hold only a name and are kept.
    """
    shield: dict[str, str] = {}

    def _keep(m: re.Match) -> str:
        token = f"\x00REF{len(shield)}\x00"
        shield[token] = m.group(0)
        return token

    text = _REFERENCE.sub(_keep, text)
    text = _remove_credentials(text, replacement)
    for token, original in shield.items():
        text = text.replace(token, original)
    return text


def _remove_credentials(text: str, replacement: str) -> str:
    text = _COOKIE_HEADER.sub(lambda m: m.group(1) + replacement, text)
    text = _AUTH_HEADER.sub(lambda m: m.group(0) if "\x00REF" in m.group(2) else m.group(1) + replacement, text)
    text = _BEARER.sub(lambda m: m.group(0) if m.group(2) == replacement else m.group(1) + replacement, text)
    text = _QUERY_SECRET.sub(lambda m: m.group(1) + replacement, text)
    text = _URL.sub(
        lambda m: m.group(0).replace(m.group(1) + "@", replacement + "@", 1) if m.group(1) else m.group(0), text
    )
    for pattern in _CREDENTIAL_FORMATS:
        text = pattern.sub(replacement, text)
    return text


def remove_secrets(value, replacement: str = "[removed]"):
    """A copy of a JSON-like value without secrets, for exports and other saved copies.

    A value is removed when its key names a secret (is_secret_key), or when it is the
    value of a {"name": "Cookie", "value": ...} pair; a nested object under a secret key
    keeps its harmless fields ({"auth": {"type": "bearer", "token": ...}} keeps the type).
    Strings lose credentials found inside them (remove_credentials).
    """
    if isinstance(value, dict):
        named = next((value[k] for k in ("name", "key") if isinstance(value.get(k), str)), None)
        out = {}
        for key, item in value.items():
            secret_key = isinstance(key, str) and is_secret_key(key)
            if is_reference(item):
                out[key] = item  # a ${secret:NAME} reference: a name, not a value
            elif key == "value" and named is not None and is_secret_key(named):
                out[key] = replacement
            elif secret_key and not isinstance(item, dict):
                out[key] = replacement
            else:
                out[key] = remove_secrets(item, replacement)
        return out
    if isinstance(value, list):
        return [remove_secrets(item, replacement) for item in value]
    if isinstance(value, str):
        return remove_credentials(value, replacement)
    return value


def restore(text: str, mapping: dict[str, str]) -> str:
    """Map reversible identifier placeholders back to their originals."""
    for placeholder, original in mapping.items():
        text = text.replace(placeholder, original)
    return text

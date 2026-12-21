"""The start of each failed reply in Verify, masked, so a tester (and the AI) can see why it failed.

In verify mode the generated script prints one ``[PA_REPLY] <url-encoded JSON>`` line per failed
HTTP request: the step's name, status, content type and the first 2 KB of the body. A load run
never prints it. Before a reply is attached to its request row:

- values from the test's data file and its sign-in secret are replaced with ``‹hidden›``;
- JSON fields with secret-looking names (token, password, api_key, ...) are replaced;
- emails, card numbers, phone numbers and similar are replaced by the guardrails' redaction.

Replies are returned to the page only; they are never saved.
"""

from __future__ import annotations

import json
import re
from urllib.parse import unquote

from perfagent.generator.k6_bot import VENDOR_LABELS
from perfagent.guardrails.redaction import redact_text, redact_value

REPLY_LIMIT = 2048
HIDDEN = "‹hidden›"
_LINE = re.compile(r"\[PA_REPLY\] ([A-Za-z0-9%!'()*._~-]+)")


def replies_from_stderr(stderr: str) -> list[dict]:
    """Each failed reply the script printed, in the order the requests were sent."""
    replies = []
    for match in _LINE.finditer(stderr or ""):
        try:
            reply = json.loads(unquote(match.group(1)))
        except (ValueError, TypeError):
            continue
        if isinstance(reply, dict) and isinstance(reply.get("name"), str):
            replies.append(reply)
    return replies


def hidden_values(data_rows: list[dict] | None = None, secrets: list[str] | None = None) -> list[str]:
    """Values that must never be shown: every data-file cell and sign-in secret of 3+ characters."""
    values = {str(value) for row in data_rows or [] for value in row.values() if value is not None}
    values |= {secret for secret in secrets or [] if secret}
    # Longest first, so a value that contains another is hidden whole.
    return sorted((value for value in values if len(value.strip()) >= 3), key=len, reverse=True)


def mask_reply(reply: dict, hidden: list[str], limit: int = REPLY_LIMIT) -> dict:
    """The reply as it may be shown: at most `limit` characters, with secrets and personal data replaced."""
    body = str(reply.get("body") or "")[:limit]
    for value in hidden:
        body = body.replace(value, HIDDEN)
    content_type = str(reply.get("type") or "")[:120]
    try:
        parsed = json.loads(body) if "json" in content_type.lower() or body.lstrip()[:1] in ("{", "[") else None
    except ValueError:
        parsed = None  # cut short at 2 KB, or not JSON after all
    counts: dict[str, int] = {}
    if parsed is not None:
        body = json.dumps(redact_value(parsed, counts, {}), ensure_ascii=False, indent=2)[: limit * 2]
    else:
        body = redact_text(body, counts, {})
    size = reply.get("size")
    return {
        "content_type": content_type,
        "body": body,
        "truncated": isinstance(size, int) and size > limit,
        "masked": sum(counts.values()) + sum(1 for value in hidden if value and value in str(reply.get("body") or "")),
    }


def attach_replies(journeys: list[dict], stderr: str, hidden: list[str]) -> None:
    """Give each failed HTTP request its masked reply, matched by step name and status, in order."""
    waiting: dict[str, list[dict]] = {}
    for reply in replies_from_stderr(stderr):
        waiting.setdefault(reply["name"], []).append(reply)
    for journey in journeys:
        for row in journey.get("requests", []):
            if row.get("kind") in ("websocket", "grpc"):
                continue
            # The script prints a reply for a failed status or a failed check (a 200 can fail one).
            queue = waiting.get(row.get("name", ""))
            if queue and queue[0].get("status") == row.get("status"):
                reply = queue.pop(0)
                row["reply"] = mask_reply(reply, hidden)
                vendor = VENDOR_LABELS.get(str(reply.get("blocked_by") or ""))
                if vendor:
                    # A WAF or CDN answered, not the site (F6): say so, and offer no AI fix.
                    row["blocked_by"] = journey["blocked_by"] = vendor

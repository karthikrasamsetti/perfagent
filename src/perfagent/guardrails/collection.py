"""Trim pasted API collections before they are stored or sent to the AI.

A HAR recording holds every header, cookie and response body the browser saw. The
AI only needs the requests: method, URL, content type and request body. Everything
else is dropped here, before redaction runs as a second line of defence.
"""

from __future__ import annotations

import json

# Request headers whose values describe the request rather than identify the user.
_SAFE_HEADERS = {"content-type", "accept", "x-requested-with"}
_MAX_BODY_CHARS = 2000


def slim_collection(text: str) -> str:
    """Return a HAR recording reduced to its requests; other text is returned as is."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return text
    entries = data.get("log", {}).get("entries") if isinstance(data, dict) else None
    if not isinstance(data.get("log") if isinstance(data, dict) else None, dict) or not isinstance(entries, list):
        return text

    requests = []
    for entry in entries:
        request = entry.get("request") if isinstance(entry, dict) else None
        if not isinstance(request, dict):
            continue
        headers = [h for h in request.get("headers") or [] if isinstance(h, dict)]
        item: dict = {
            "method": request.get("method"),
            "url": request.get("url"),
            "headers": {
                str(h.get("name")): (h.get("value") if str(h.get("name", "")).lower() in _SAFE_HEADERS else "<set>")
                for h in headers
                if not str(h.get("name", "")).startswith(":")
            },
        }
        post = request.get("postData")
        if isinstance(post, dict) and isinstance(post.get("text"), str):
            item["body"] = post["text"][:_MAX_BODY_CHARS]
        response = entry.get("response")
        if isinstance(response, dict) and "status" in response:
            item["status"] = response.get("status")
        requests.append(item)
    return json.dumps({"har_requests": requests}, ensure_ascii=False)


__all__ = ["slim_collection"]

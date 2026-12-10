"""A development stand-in for the sign-in gateway, to try hosted mode on one machine.

Hosted PerfAgent trusts a gateway in front of it to say who each person is. This proxy
plays that part locally: it forwards every request to a PerfAgent server running in
managed mode and adds the gateway headers for the person you choose. It is for local
trials only. It listens on 127.0.0.1, performs no real sign-in, and must never be exposed.

    # 1. PerfAgent in hosted mode, with its own throw-away database
    PERFAGENT_ACCESS_MODE=managed PERFAGENT_GATEWAY_SECRET=dev-gateway-secret-at-least-32-characters \\
    PERFAGENT_WORKSPACE_MEMBERS='["founder"]' DATABASE_URL=sqlite:///hosted-trial.db \\
    uv run uvicorn perfagent.api.app:app --port 8090

    # 2. This gateway in front of it
    uv run python scripts/dev_gateway.py

Then open http://127.0.0.1:8091/workspace. You start as "founder" (owner of the local
organization). Switch person at http://127.0.0.1:8091/__dev/as?subject=dana , for
example to accept an invitation link as someone else.
"""

from __future__ import annotations

import argparse
import html
import re
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import httpx

GATEWAY_HEADERS = {"x-perfagent-gateway-secret", "x-perfagent-subject", "x-perfagent-assurance"}
HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "transfer-encoding",
    "te",
    "trailer",
    "upgrade",
    "proxy-authorization",
    "proxy-authenticate",
    "host",
    "content-length",
}
SUBJECT = re.compile(r"[A-Za-z0-9._@-]{1,64}")


def make_handler(upstream: str, secret: str, default_subject: str):
    client = httpx.Client(base_url=upstream, timeout=120, follow_redirects=False)

    class Gateway(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _subject(self) -> str:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            chosen = cookie["dev_subject"].value if "dev_subject" in cookie else default_subject
            return chosen if SUBJECT.fullmatch(chosen) else default_subject

        def _switch(self) -> None:
            query = parse_qs(urlsplit(self.path).query)
            subject = (query.get("subject") or [default_subject])[0]
            if not SUBJECT.fullmatch(subject):
                self.send_error(400, "Use letters, digits, '.', '_', '@' or '-'.")
                return
            back = (query.get("next") or ["/workspace"])[0]
            back = back if back.startswith("/") and not back.startswith("//") else "/workspace"
            self.send_response(303)
            self.send_header("Set-Cookie", f"dev_subject={subject}; Path=/; SameSite=Lax; HttpOnly")
            self.send_header("Location", back)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _who(self) -> None:
            body = (
                f"<!doctype html><meta charset=utf-8><title>Development gateway</title>"
                f"<p>Signed in as <strong>{html.escape(self._subject())}</strong> through the development gateway.</p>"
                f"<p>Switch: <a href='/__dev/as?subject=founder'>founder</a> · <a href='/__dev/as?subject=dana'>dana</a> · "
                f"<a href='/__dev/as?subject=newcomer'>newcomer</a></p>"
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _forward(self) -> None:
            path = urlsplit(self.path)
            if path.path == "/__dev/as":
                return self._switch()
            if path.path == "/__dev":
                return self._who()
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            headers = {
                k: v
                for k, v in self.headers.items()
                if k.lower() not in HOP_BY_HOP and k.lower() not in GATEWAY_HEADERS
            }
            headers.update(
                {
                    "X-PerfAgent-Gateway-Secret": secret,
                    "X-PerfAgent-Subject": self._subject(),
                    "X-PerfAgent-Assurance": "mfa",
                }
            )
            # Keep the browser's host, as a real gateway does, so PerfAgent's same-origin checks pass.
            if self.headers.get("Host"):
                headers["Host"] = self.headers["Host"]
            try:
                response = client.request(self.command, self.path, headers=headers, content=body)
            except httpx.HTTPError as error:
                self.send_error(502, f"PerfAgent at {upstream} did not answer: {type(error).__name__}")
                return
            self.send_response(response.status_code)
            for key, value in response.headers.multi_items():
                if key.lower() not in HOP_BY_HOP and key.lower() != "content-encoding":
                    self.send_header(key, value)
            content = response.content
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(content)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _forward

        def log_message(self, fmt, *args):  # quieter console: method, path, status
            print(f"[{self._subject()}] {fmt % args}")

    return Gateway


def main() -> None:
    parser = argparse.ArgumentParser(description="Development sign-in gateway for trying hosted PerfAgent locally.")
    parser.add_argument("--port", type=int, default=8091)
    parser.add_argument("--upstream", default="http://127.0.0.1:8090")
    parser.add_argument("--secret", default="dev-gateway-secret-at-least-32-characters")
    parser.add_argument("--subject", default="founder", help="who you are until you switch")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.upstream, args.secret, args.subject))
    print(f"Development gateway on http://127.0.0.1:{args.port}/workspace -> {args.upstream} (as {args.subject})")
    print(
        f"Switch person: http://127.0.0.1:{args.port}/__dev/as?subject=dana   Who am I: http://127.0.0.1:{args.port}/__dev"
    )
    server.serve_forever()


if __name__ == "__main__":
    main()

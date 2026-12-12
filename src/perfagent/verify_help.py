"""Fix it in Verify: a plain suggestion for each request or check that failed in Verify test.

Suggestions come from what Verify observed (status, connection error, failed checks, an
unfinished journey) and the saved plan (the step's path, captured values, sign-in). They
are advice for the tester; nothing is changed.
"""

from __future__ import annotations

import re

from perfagent.contracts.load_model import LoadModel

_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _fix(title: str, detail: str, where: str = "Review") -> dict:
    return {"title": title, "detail": detail, "where": where}


def _connection(code: str, error: str) -> dict:
    number = int(code) if code.isdigit() else 0
    if 1100 <= number < 1200:
        return _fix(
            "The site's name could not be found",
            "The host in the target address does not resolve from this computer. Check the target URL for a typo, "
            "or connect to the network (VPN) the site needs.",
            "Project settings",
        )
    if 1300 <= number < 1400:
        return _fix(
            "The secure connection failed",
            "The site's certificate was not accepted. Use the address the certificate is issued for, or ask for a "
            "test certificate this computer trusts.",
            "Project settings",
        )
    if number in {1050, 1211} or "timeout" in error.lower():
        return _fix(
            "The site did not answer in time",
            "The request timed out before a reply. Check that the site is up and reachable from this computer; a "
            "slow first request after a deploy can also time out, so try Verify test once more.",
        )
    return _fix(
        "The site did not answer",
        "No connection could be made" + (f" ({error})" if error else "") + ". Check that the site is running and "
        "that the target address and port are right for this environment.",
        "Project settings",
    )


def _status(status: int, step, model: LoadModel | None, earlier_failed: bool) -> dict | None:
    path = step.path if step is not None else ""
    used = sorted(set(_VAR.findall(path)))
    signs_in = bool(
        model
        and (model.auth or any(ex.var == "token" for sc in model.scenarios for s in sc.steps for ex in s.extract or []))
    )
    if 300 <= status < 400:
        return _fix(
            "The site redirected the request",
            "Verify does not follow redirects, so the step should use the final address. This is often https instead "
            "of http, or a missing trailing slash.",
        )
    if status == 401:
        if earlier_failed:
            return _fix(
                "Sign-in failed earlier, so this request had no token",
                "Fix the first failed request (usually sign-in) and verify again; this one should then pass.",
            )
        if not signs_in:
            return _fix(
                "The site wants a signed-in user",
                "Add a sign-in step that captures the token, or set up Sign-in in Review, and attach a test "
                "account data file.",
            )
        return _fix(
            "The sign-in token was not accepted",
            "Check that this step sends Authorization: Bearer ${token} and that the test account in the data file "
            "can sign in.",
        )
    if status == 403:
        return _fix(
            "Signed in, but not allowed",
            "The test account lacks permission for this request, or a CSRF or bot rule blocks it. Use an account "
            "with the right role, or ask for the test environment to allow it.",
        )
    if status == 404:
        if used:
            names = ", ".join("${" + name + "}" for name in used)
            return _fix(
                "The address points at something that does not exist",
                f"This path uses {names}. Check that an earlier step captures it from a real reply (Review → "
                "Follow the test data), and that the earlier step passed.",
            )
        return _fix(
            "The address was not found",
            "Check the path and the target's base path (for example /api or /v1) against the API description.",
        )
    if status == 405:
        return _fix(
            "The method is not allowed", "The site does not accept this method on this path. Check the API description."
        )
    if status in {400, 422}:
        return _fix(
            "The site rejected what was sent",
            "A required field may be missing, or a value from the data file may be empty or in the wrong format. "
            "Compare the body with the API description or a working request.",
        )
    if status == 409:
        return _fix(
            "The data already exists",
            "Every user sends the same value. Make it unique with ${uuid} or ${randomEmail}, or use a data file "
            "with one row per user.",
        )
    if status == 429:
        return _fix(
            "The site is limiting requests",
            "A rate limit answered. Lower the rate, or ask for the test account or this computer to be allowed more.",
        )
    if status >= 500:
        return _fix(
            "The site failed on its side",
            "The request reached the site and the server returned an error. Check the server's logs; if it repeats "
            "with a valid request, report it to the team that owns the service before running load.",
        )
    return None


def suggest_fixes(journeys: list[dict], model: LoadModel | None = None) -> list[dict]:
    """Add ``step`` (method and path from the plan) and ``fix`` to failed requests, and a
    journey-level ``fix`` when the journey stopped or a check failed with good replies."""
    steps = {}
    if model is not None:
        for scenario in model.scenarios:
            for step in scenario.steps:
                steps.setdefault(step.name, step)
    for journey in journeys:
        earlier_failed = False
        for request in journey.get("requests", []):
            step = steps.get(request.get("name") or "")
            kind = request.get("kind")
            if step is not None:
                method = {"websocket": "WS", "grpc": "gRPC"}.get(step.kind, step.method.value)
                request["step"] = {"method": method, "path": step.path}
            if request.get("ok"):
                continue
            if kind in ("websocket", "grpc"):
                # Its checks are listed with it; say which one failed rather than guess at HTTP causes.
                error = str(request.get("error") or "")
                if kind == "grpc" and "can't get method on service" in error:
                    detail = (
                        "Server reflection listed a service it could not describe, so k6 stopped. The service's "
                        "reflection must describe every service it lists (or list only the ones it can describe)."
                    )
                elif kind == "grpc" and ("list services" in error or "reflection" in error.lower()):
                    detail = (
                        "The service did not answer server reflection, so the method could not be found. Turn "
                        "reflection on in the service (both grpc.reflection.v1 and v1alpha are safest), or add the "
                        "service's .proto file to the step in Review."
                    )
                elif kind == "grpc" and ("connection refused" in error or "Unavailable" in error or "dial" in error):
                    detail = "Nothing answered on the gRPC port. Check the port in the step and that the service runs."
                elif (
                    kind == "grpc"
                    and step is not None
                    and step.grpc.streaming == "none"
                    and error.lower() in ("status internal", "status unimplemented")
                ):
                    detail = (
                        "The service ended the call with an error and no message. If this method sends a stream of "
                        "replies or takes a stream of requests, set the step's call type to match."
                    )
                elif kind == "grpc" and ("not found" in error.lower() and "method" in error.lower()):
                    detail = "The service has no such method. Check the package, service and method names."
                else:
                    detail = (
                        "Look at the failed check under this step. Compare the path and the reply check with what "
                        "the server really sends."
                    )
                request["fix"] = _fix(
                    "The WebSocket session failed" if kind == "websocket" else "The gRPC call failed",
                    detail + (f" k6 said: {error}" if error else ""),
                )
                continue
            # k6 also gives HTTP 4xx/5xx replies an error code (1400-1599), so a reply with a
            # status is judged by its status; only no status at all is a connection problem.
            if not request.get("status"):
                request["fix"] = _connection(str(request.get("error_code") or ""), str(request.get("error") or ""))
            else:
                request["fix"] = _status(int(request.get("status") or 0), step, model, earlier_failed)
            earlier_failed = True
        failed_checks = [c["name"] for c in journey.get("checks", []) if not c.get("ok")]
        if journey.get("ok"):
            continue
        if failed_checks and not earlier_failed:
            journey["fix"] = _fix(
                "The replies came back, but a check did not match",
                "Checks failed: " + ", ".join(failed_checks[:3]) + ". Open the step in Review and compare the check "
                "with a real reply; the check may expect a field or text the site does not send.",
            )
        elif not journey.get("completed") and not earlier_failed:
            journey["fix"] = _fix(
                "The journey stopped before its last request",
                "The script stopped with an error, often because a value it needed (an id or token) was missing from "
                "a reply. Check Follow the test data in Review.",
            )
        elif not journey.get("requests"):
            journey["fix"] = _fix(
                "The journey sent no requests",
                "Nothing was sent. Check that the journey has requests and that its data file has rows.",
            )
    return journeys


__all__ = ["suggest_fixes"]

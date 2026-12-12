"""FEAT-3: Verify test explains each failure and suggests a fix."""

from __future__ import annotations

from perfagent.contracts.load_model import LoadModel
from perfagent.runner.validator import _shown_name
from perfagent.verify_help import suggest_fixes

MODEL = LoadModel.model_validate(
    {
        "target_base_url": "https://shop.example.test",
        "scenarios": [
            {
                "name": "Buy",
                "steps": [
                    {"name": "Sign in", "method": "POST", "path": "/auth/login"},
                    {"name": "Add item", "method": "POST", "path": "/carts/${cart_id}/items"},
                    {"name": "Order", "method": "POST", "path": "/orders"},
                ],
            }
        ],
        "load_profile": {"stages": [{"duration_seconds": 10, "target_users": 1}]},
    }
)


def journey(*requests, checks=(), completed=True):
    items = [
        {"method": "POST", "ok": 200 <= status < 400, "status": status, "name": name, **extra}
        for name, status, extra in requests
    ]
    return {
        "name": "buy",
        "requests": items,
        "checks": [{"name": n, "ok": ok} for n, ok in checks],
        "completed": completed,
        "ok": all(i["ok"] for i in items) and completed and all(ok for _, ok in checks),
    }


def fixes(j):
    suggest_fixes([j], MODEL)
    return [r.get("fix", {}).get("title") for r in j["requests"]]


def test_a_missing_id_in_the_path_points_at_follow_the_test_data():
    j = journey(("Sign in", 200, {}), ("Add item", 404, {}))
    assert fixes(j) == [None, "The address points at something that does not exist"]
    assert "${cart_id}" in j["requests"][1]["fix"]["detail"]
    assert j["requests"][1]["step"] == {"method": "POST", "path": "/carts/${cart_id}/items"}


def test_a_later_401_after_a_failed_sign_in_blames_the_sign_in():
    j = journey(("Sign in", 500, {}), ("Order", 401, {}))
    assert fixes(j) == ["The site failed on its side", "Sign-in failed earlier, so this request had no token"]


def test_a_401_without_any_sign_in_asks_for_one():
    j = journey(("Order", 401, {}))
    assert fixes(j) == ["The site wants a signed-in user"]


def test_connection_errors_name_the_cause():
    refused = journey(("Sign in", 0, {"error_code": "1212", "error": "dial: connection refused"}))
    assert fixes(refused) == ["The site did not answer"]
    assert "connection refused" in refused["requests"][0]["fix"]["detail"]
    assert fixes(journey(("Sign in", 0, {"error_code": "1101", "error": "lookup failed"}))) == [
        "The site's name could not be found"
    ]
    assert fixes(journey(("Sign in", 0, {"error_code": "1050", "error": "request timeout"}))) == [
        "The site did not answer in time"
    ]
    assert fixes(journey(("Sign in", 0, {"error_code": "1310", "error": "x509"}))) == ["The secure connection failed"]


def test_common_statuses_have_plain_fixes():
    titles = {status: fixes(journey(("Order", status, {})))[0] for status in (301, 400, 403, 405, 409, 422, 429, 503)}
    assert titles[301] is None  # 3xx counts as answered in Verify; no fix
    assert titles[400] == titles[422] == "The site rejected what was sent"
    assert titles[409] == "The data already exists"
    assert titles[429] == "The site is limiting requests"
    assert titles[503] == "The site failed on its side"
    assert titles[403] == "Signed in, but not allowed"


def test_a_reply_with_a_k6_error_code_is_judged_by_its_status():
    # Real k6 gives 4xx/5xx replies an error code (1400-1599): the site did answer.
    assert fixes(journey(("Add to cart", 422, {"error_code": "1422", "error": ""}))) == [
        "The site rejected what was sent"
    ]
    assert fixes(journey(("Add to cart", 503, {"error_code": "1503", "error": ""}))) == ["The site failed on its side"]


def test_journey_level_fixes_for_failed_checks_and_unfinished_journeys():
    checked = journey(("Sign in", 200, {}), checks=[("token exists", False)])
    suggest_fixes([checked], MODEL)
    assert checked["fix"]["title"] == "The replies came back, but a check did not match"
    stopped = journey(("Sign in", 200, {}), completed=False)
    suggest_fixes([stopped], MODEL)
    assert stopped["fix"]["title"] == "The journey stopped before its last request"
    passed = journey(("Sign in", 200, {}))
    suggest_fixes([passed], MODEL)
    assert "fix" not in passed


def test_unnamed_requests_show_their_url_without_secrets():
    assert _shown_name("https://user:pw@shop.test:8443/a/b?token=abc#x") == "https://shop.test:8443/a/b"
    assert _shown_name("Sign in") == "Sign in"

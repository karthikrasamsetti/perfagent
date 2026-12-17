"""Rules Describe on real-app shapes: descriptions, nested resources and signing out."""

from __future__ import annotations

from perfagent.describe.compose import compose
from perfagent.importers.endpoints import ImportedEndpoint


def _ep(method: str, path: str, description: str = "", needs_auth: bool = False, body=None) -> ImportedEndpoint:
    return ImportedEndpoint(method=method, path=path, description=description, needs_auth=needs_auth, example_body=body)


SSO = [
    _ep("POST", "/realms/{realm}/protocol/openid-connect/token", "Get a token"),
    _ep("GET", "/realms/{realm}/protocol/openid-connect/userinfo", "The signed-in user's profile", True),
    _ep("POST", "/realms/{realm}/protocol/openid-connect/logout", "Sign out", True),
    _ep("POST", "/admin/realms/{realm}/logout", "Sign everyone out (admin)", True),
]


def _journey(endpoints, notes):
    return [f"{step['method']} {step['path']}" for step in compose(endpoints, notes).steps]


def test_a_read_is_found_by_its_description():
    journey = _journey(SSO, "Users read their profile.")
    assert "GET /realms/${realm}/protocol/openid-connect/userinfo" in journey
    # It needs sign-in, so the token request comes first.
    assert journey[0] == "POST /realms/${realm}/protocol/openid-connect/token"


def test_sign_out_only_when_the_notes_say_so_and_always_last():
    assert not any("logout" in step for step in _journey(SSO, "Users read their profile."))
    journey = _journey(SSO, "Users sign in, read their profile, then sign out.")
    assert journey[-1] == "POST /realms/${realm}/protocol/openid-connect/logout"
    assert not any(step.startswith("POST /admin") for step in journey)


def test_sign_out_in_a_negated_clause_is_not_chosen():
    journey = _journey(SSO, "Users read their profile but never sign out.")
    assert not any("logout" in step for step in journey)


def test_a_parent_item_is_read_before_requests_under_it():
    endpoints = [
        _ep("GET", "/api/v1/repos/{owner}/{repo}", "One repository", True),
        _ep("GET", "/api/v1/repos/{owner}/{repo}/issues", "List issues", True),
        _ep("POST", "/api/v1/repos/{owner}/{repo}/issues", "Create an issue", True, {"title": "t"}),
    ]
    journey = _journey(endpoints, "Developers open a repository, list its issues and create an issue.")
    assert journey == [
        "GET /api/v1/repos/${owner}/${repo}",
        "GET /api/v1/repos/${owner}/${repo}/issues",
        "POST /api/v1/repos/${owner}/${repo}/issues",
    ]


def test_descriptions_never_choose_writes():
    endpoints = [
        _ep("GET", "/items", "List items"),
        _ep("POST", "/feedback", "Send a rating for an item", body={"rating": 5}),
    ]
    assert _journey(endpoints, "People rate items.") == ["GET /items"]

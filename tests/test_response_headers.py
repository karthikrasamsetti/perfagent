"""The workspace pages and API send the browser hardening headers a scanner looks for."""

from fastapi.testclient import TestClient

from perfagent.api.app import app


def _csp(response) -> dict[str, str]:
    parts = (p.strip().split(" ", 1) for p in response.headers["content-security-policy"].split(";"))
    return {p[0]: p[1] if len(p) > 1 else "" for p in parts}


def test_workspace_page_policy():
    with TestClient(app) as client:
        page = client.get("/")
    assert page.status_code == 200
    policy = _csp(page)
    assert policy["frame-ancestors"] == "'none'"
    assert policy["object-src"] == "'none'"
    assert policy["connect-src"] == "'self'"
    # Still needed: workspace/controller.js writes inline onclick= handlers (see browser_security).
    assert "'unsafe-inline'" in policy["script-src"]


def test_every_response_has_isolation_headers():
    with TestClient(app) as client:
        for path in ("/", "/api/health"):
            response = client.get(path)
            assert response.headers["cross-origin-opener-policy"] == "same-origin"
            assert response.headers["cross-origin-resource-policy"] == "same-site"
            permissions = response.headers["permissions-policy"]
            assert "camera=()" in permissions and "clipboard" not in permissions
            assert response.headers["x-frame-options"] == "DENY"

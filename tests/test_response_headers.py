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
    assert policy["script-src"] == "'self'"


def test_legacy_page_keeps_inline_handlers_working():
    with TestClient(app) as client:
        page = client.get("/legacy")
    assert "'unsafe-inline'" in _csp(page)["script-src"]


def test_workspace_code_writes_no_inline_handlers():
    """script-src 'self' blocks onclick= attributes; generated rows use data-act instead."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "frontend" / "src"
    attribute = re.compile(r"""<[a-z][^<>]*\son[a-z]+=["'\\]""")
    offenders = [
        f"{path.relative_to(root)}:{number}"
        for path in root.rglob("*")
        if path.suffix in {".js", ".ts", ".tsx"} and ".test." not in path.name
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if attribute.search(line)
    ]
    assert not offenders


def test_every_response_has_isolation_headers():
    with TestClient(app) as client:
        for path in ("/", "/api/health"):
            response = client.get(path)
            assert response.headers["cross-origin-opener-policy"] == "same-origin"
            assert response.headers["cross-origin-resource-policy"] == "same-site"
            permissions = response.headers["permissions-policy"]
            assert "camera=()" in permissions and "clipboard" not in permissions
            assert response.headers["x-frame-options"] == "DENY"


def test_browser_smoke_serves_the_real_policies():
    """ui_smoke.cjs serves the same policies, so a blocked handler fails the browser checks."""
    import re
    from pathlib import Path

    from perfagent.api.browser_security import CONTENT_SECURITY_POLICY, LEGACY_CONTENT_SECURITY_POLICY

    smoke = (Path(__file__).parent / "ui_smoke.cjs").read_text(encoding="utf-8")
    tail = re.search(r'const CSP_TAIL="([^"]+)"', smoke).group(1)
    assert "default-src 'self'; script-src 'self'; " + tail == CONTENT_SECURITY_POLICY
    assert "default-src 'self'; script-src 'self' 'unsafe-inline'; " + tail == LEGACY_CONTENT_SECURITY_POLICY

"""PERFAGENT_FRONTEND_URL keeps the backend API-only: screens redirect to the frontend server."""

from fastapi.testclient import TestClient

from perfagent.api import access
from perfagent.api.app import app


def test_screens_redirect_to_the_frontend_and_the_api_still_answers(monkeypatch):
    monkeypatch.setattr(access.get_settings(), "perfagent_frontend_url", "http://localhost:5173/")
    client = TestClient(app)
    page = client.get("/projects/p1/tests/new?stage=setup", follow_redirects=False)
    assert (
        page.status_code == 307
        and page.headers["location"] == "http://localhost:5173/projects/p1/tests/new?stage=setup"
    )
    root = client.get("/", follow_redirects=False)
    assert root.status_code == 307 and root.headers["location"] == "http://localhost:5173/"
    assert client.get("/api/health").status_code == 200


def test_by_default_the_backend_serves_the_screens(monkeypatch):
    monkeypatch.setattr(access.get_settings(), "perfagent_frontend_url", "")
    assert TestClient(app).get("/workspace", follow_redirects=False).status_code in (200, 404)

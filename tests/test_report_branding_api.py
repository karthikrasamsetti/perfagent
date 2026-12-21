"""F4: report branding is saved per project, kept by the project form, and never listed."""

from __future__ import annotations

from tests.test_projects import project
from tests.test_report_branding import jpeg, png
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture


def _path(project_id):
    return f"/api/projects/{project_id}/report-branding"


def test_branding_round_trip_with_logo(setup):
    client, _, _, _, _ = setup
    created = project(client, "Branded")
    path = _path(created["project_id"])
    assert client.get(path).json() == {
        "company_name": "",
        "prepared_by": "",
        "client_name": "",
        "footer": "",
        "accent": "",
        "logo": None,
    }
    saved = client.put(path, json={"company_name": " Acme  QA ", "client_name": "Shop Ltd", "accent": "#1F4E9C"})
    assert saved.status_code == 200, saved.text
    assert saved.json()["company_name"] == "Acme QA" and saved.json()["accent"] == "#1f4e9c"
    logo = client.post(path + "/logo", files={"file": ("logo.png", png(120, 40), "image/png")})
    assert logo.status_code == 200, logo.text
    assert logo.json()["logo"]["width"] == 120 and logo.json()["logo"]["data_url"].startswith("data:image/png;base64,")
    # Saving the text again keeps the logo; the logo field in a PUT is ignored.
    again = client.put(path, json={"company_name": "Acme", "logo": {"type": "image/svg+xml", "data": "x"}}).json()
    assert again["logo"]["type"] == "image/png" and again["client_name"] == ""
    assert client.delete(path + "/logo").json()["logo"] is None
    assert client.get(path).json()["company_name"] == "Acme"


def test_project_form_keeps_branding_and_lists_never_carry_it(setup):
    client, _, _, _, _ = setup
    created = project(client, "Kept")
    path = _path(created["project_id"])
    client.put(path, json={"company_name": "Acme"})
    client.post(path + "/logo", files={"file": ("logo.jpg", jpeg(), "image/jpeg")})
    form = client.put(
        f"/api/projects/{created['project_id']}", json={"name": "Kept", "target_url": "http://fixture.test"}
    )
    assert form.status_code == 200 and "report_branding" not in form.json()
    listed = client.get("/api/projects").json()["projects"]
    assert all("report_branding" not in item for item in listed)
    branding = client.get(path).json()
    assert branding["company_name"] == "Acme" and branding["logo"]["type"] == "image/jpeg"


def test_bad_branding_is_refused_with_a_reason(setup):
    client, _, _, _, _ = setup
    path = _path(project(client, "Refused")["project_id"])
    pale = client.put(path, json={"accent": "#ffff00"})
    assert pale.status_code == 422 and "darker colour" in pale.json()["detail"]
    assert client.put(path, json={"accent": "#1f4e9c;}"}).status_code == 422
    assert client.put(path, json={"company_name": "x" * 81}).status_code == 422
    assert client.put(path, json=["not", "an", "object"]).status_code == 422
    svg = client.post(path + "/logo", files={"file": ("logo.svg", b"<svg onload='x'/>", "image/svg+xml")})
    assert svg.status_code == 415 and "PNG or JPEG" in svg.json()["detail"]
    big = client.post(path + "/logo", files={"file": ("logo.png", b"\x89PNG" + b"0" * 100_001, "image/png")})
    assert big.status_code == 413
    assert client.get(_path("missing")).status_code == 404

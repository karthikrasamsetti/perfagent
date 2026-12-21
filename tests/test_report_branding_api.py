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


# ---- F4 batch 4: branding in the full HTML report ------------------------------------------


def _full_report(**kw):
    from perfagent.analyzer.narrator import Narrative
    from perfagent.analyzer.report import render_report_html

    return render_report_html(
        target="https://fixture.test",
        tool="k6",
        snapshot={"requests": 2},
        verdict={"checks": []},
        narrative=Narrative(headline="h", summary="s", observations=[], recommendations=[]),
        **kw,
    )


def _no_clock(page):
    import re

    return re.sub(r"Generated: [0-9: -]+UTC", "", page)


def test_full_report_is_unchanged_without_branding():
    from perfagent.analyzer.branding import ReportBranding

    plain = _no_clock(_full_report())
    assert plain == _no_clock(_full_report(branding=None)) == _no_clock(_full_report(branding=ReportBranding()))
    assert 'class="brand"' not in plain and "img-src" not in plain


def test_full_report_shows_branding_and_allows_only_its_own_image():
    from perfagent.analyzer.branding import ReportBranding, logo_from_upload

    text_only = ReportBranding(
        company_name="Acme <QA>", client_name="Shop Ltd", accent="#1f4e9c", footer="Confidential"
    )
    page = _full_report(branding=text_only)
    assert '<header class="brand"><div><strong>Acme &lt;QA&gt;</strong><span>Prepared for Shop Ltd</span>' in page
    assert "th { background:#1f4e9c; }" in page and "<footer>Confidential</footer>" in page
    assert "img-src" not in page and "<img" not in page
    with_logo = _full_report(branding=text_only.model_copy(update={"logo": logo_from_upload(png())}))
    assert "style-src 'unsafe-inline'; img-src data:; base-uri 'none'" in with_logo
    assert "<img src='data:image/png;base64," in with_logo


def test_report_download_uses_the_project_branding(setup):
    import json

    client, _, _, _, _ = setup
    project_id = project(client, "Branded download")["project_id"]
    assert client.put("/api/plans/plan/project", json={"project_id": project_id}).status_code == 200
    summary = {
        "metrics": {
            "http_reqs": {"values": {"count": 10, "rate": 5}},
            "http_req_duration": {"values": {"p(95)": 80}},
            "http_req_failed": {"values": {"rate": 0}},
        }
    }
    fields = {"plan_id": "plan", "target": "https://fixture.test", "environment": "qa", "release": "v1"}
    upload = client.post(
        f"/api/projects/{project_id}/ci-results",
        data=fields,
        files={"file": ("summary.json", json.dumps(summary), "application/json")},
    )
    assert upload.status_code == 200, upload.text
    path = f"/api/runs/{upload.json()['run_id']}/report/download"
    assert 'class="brand"' not in client.get(path).text
    client.put(_path(project_id), json={"company_name": "Acme QA", "footer": "Confidential"})
    branded = client.get(path).text
    assert "<strong>Acme QA</strong>" in branded and "<footer>Confidential</footer>" in branded

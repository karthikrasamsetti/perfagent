"""Sites an organization may test in hosted mode (phase O4)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from perfagent.api import targets
from perfagent.tenancy import organization
from tests.test_org_members import _join, _new_org


@pytest.fixture
def proof(monkeypatch):
    published = {}
    monkeypatch.setattr(targets, "fetch_proof", lambda origin: published.get(origin, ""))
    return published


def test_admins_add_a_site_and_verify_it_with_the_published_token(hosted, proof):
    acme = _new_org(hosted)
    added = hosted(
        "POST",
        "/api/organization/targets",
        "founder",
        acme,
        json={"url": "https://Shop.Example.com/"},
    )
    assert added.status_code == 200, added.text
    site = added.json()
    assert site["origin"] == "https://shop.example.com" and site["verified"] is False
    assert site["proof_url"] == "https://shop.example.com/.well-known/perfagent-verification.txt"

    refused = hosted("POST", f"/api/organization/targets/{site['id']}/verify", "founder", acme)
    assert refused.status_code == 409

    proof["https://shop.example.com"] = site["proof_content"] + "\n"
    verified = hosted(
        "POST", f"/api/organization/targets/{site['id']}/verify", "founder", acme
    ).json()
    assert verified["verified"] is True and "token" not in verified
    with organization(acme):
        assert targets.verified_origins() == ["https://shop.example.com"]


def test_only_https_site_addresses_are_accepted(hosted):
    acme = _new_org(hosted)
    for url in ("http://shop.example.com", "https://shop.example.com/checkout", "shop.example.com"):
        assert (
            hosted(
                "POST", "/api/organization/targets", "founder", acme, json={"url": url}
            ).status_code
            == 422
        ), url


def test_members_see_sites_but_only_admins_manage_them(hosted, proof):
    acme = _new_org(hosted)
    _join(hosted, acme, "dana@example.com", "member", "dana")
    site = hosted(
        "POST",
        "/api/organization/targets",
        "founder",
        acme,
        json={"url": "https://shop.example.com"},
    ).json()
    listed = hosted("GET", "/api/organization/targets", "dana", acme).json()["targets"]
    assert [t["origin"] for t in listed] == ["https://shop.example.com"] and "token" not in listed[
        0
    ]
    assert (
        hosted(
            "POST", "/api/organization/targets", "dana", acme, json={"url": "https://x.example.com"}
        ).status_code
        == 403
    )
    assert (
        hosted("POST", f"/api/organization/targets/{site['id']}/verify", "dana", acme).status_code
        == 403
    )
    assert (
        hosted("DELETE", f"/api/organization/targets/{site['id']}", "dana", acme).status_code == 403
    )
    assert (
        hosted("DELETE", f"/api/organization/targets/{site['id']}", "founder", acme).status_code
        == 200
    )
    assert hosted("GET", "/api/organization/targets", "founder", acme).json()["targets"] == []


def test_a_verified_site_counts_only_for_its_own_organization(hosted, proof):
    acme = _new_org(hosted)
    other = _new_org(hosted, slug="globex")
    site = hosted(
        "POST",
        "/api/organization/targets",
        "founder",
        acme,
        json={"url": "https://shop.example.com"},
    ).json()
    proof["https://shop.example.com"] = site["proof_content"]
    hosted("POST", f"/api/organization/targets/{site['id']}/verify", "founder", acme)
    with organization(other):
        assert targets.verified_origins() == []
    assert (
        hosted(
            "POST", f"/api/organization/targets/{site['id']}/verify", "founder", other
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    "host", ["localhost", "127.0.0.1", "10.0.0.8", "192.168.1.1", "169.254.169.254", "[::1]"]
)
def test_the_proof_is_never_fetched_from_internal_addresses(host):
    with pytest.raises(HTTPException) as refused:
        targets.fetch_proof(f"https://{host}")
    assert refused.value.status_code == 422


def test_hosted_readiness_accepts_only_verified_sites_and_shows_organization_limits(monkeypatch):
    from fastapi.testclient import TestClient

    from perfagent.api import app as api
    from perfagent.contracts.load_model import LoadModel
    from perfagent.db import get_session
    from perfagent.db.models import ApprovedTargetRow, PlanRow

    monkeypatch.setattr(api, "build_provider", lambda: None)
    model = LoadModel.model_validate(
        {
            "target_base_url": "https://shop.example.com",
            "environment": "staging",
            "scenarios": [{"name": "browse", "steps": [{"name": "products", "path": "/products"}]}],
            "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 3}]},
            "thresholds": [{"metric": "p95_ms", "op": "<", "value": 500}],
        }
    )
    with get_session() as session:
        session.add(
            PlanRow(
                id="plan",
                target_base_url=model.target_base_url,
                goal="fixture",
                load_model_json=model.model_dump_json(),
            )
        )
        session.add(
            ApprovedTargetRow(origin="https://shop.example.com", token="t", created_by="founder")
        )
        session.commit()
    client = TestClient(api.app)
    script_id = client.post("/api/plan/plan/generate", json={"tool": "k6"}).json()["script_id"]
    monkeypatch.setattr(api, "managed_execution_blocked", lambda: True)

    def checks():
        return {
            c["name"]: c["ok"]
            for c in client.get(f"/api/scripts/{script_id}/readiness").json()["checks"]
        }

    assert checks()["Approved origin"] is False  # added but not yet proven
    with get_session() as session:
        row = session.query(ApprovedTargetRow).one()
        row.verified_at = targets._naive_utc()
        session.commit()
    assert checks()["Approved origin"] is True
    assert checks()["Organization limits"] is True


def test_a_site_that_does_not_resolve_is_reported_as_not_found():
    with pytest.raises(HTTPException) as refused:
        targets.fetch_proof("https://shop.acme-retail.invalid")
    assert refused.value.status_code == 422 and "could not be found" in refused.value.detail

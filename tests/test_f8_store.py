"""F8 batch B1: the secret store core (keys, encryption, tables, routes, export, project delete).

Each test has its own throw-away database (conftest). The local key file always goes to a
temp PERFAGENT_HOME; nothing is written under the real home folder. Hosted tests run the
real app in managed mode behind the simulated gateway, like the organization tests.
"""

from __future__ import annotations

import base64
import json
import os
import stat
import threading

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from perfagent.config import Settings
from perfagent.db import get_session
from perfagent.db import models as m
from perfagent.secret_store import crypto, keyfile, keys, store
from perfagent.tenancy import organization, unscoped
from tests.conftest import GATEWAY_SECRET
from tests.test_org_members import _join, _new_org

VALUE = "s3cr3t-Value-9QzX"  # never allowed in any response
KEY_A = base64.b64encode(b"A" * 32).decode()
KEY_B = base64.b64encode(b"B" * 32).decode()
SCOPE = {"org_id": "local", "project_id": "p1", "environment_id": "e1", "purpose": "request", "name": "API_KEY"}


def _settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


@pytest.fixture
def local(monkeypatch, tmp_path):
    """The local app with its key file in a temp PERFAGENT_HOME. Yields (client, home)."""
    from perfagent import config

    settings = _settings(perfagent_home=str(tmp_path / "home"))
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    from perfagent.api.app import app

    with TestClient(app) as client:
        yield client, tmp_path / "home"


def _project(org_id: str = "local", name: str = "Shop") -> str:
    with organization(org_id), get_session() as session:
        project = m.ProjectRow(name=name)
        session.add(project)
        session.commit()
        return project.id


def _environment(client, project_id, name="Staging", target="https://staging.shop.test", **extra):
    response = client.post(
        f"/api/projects/{project_id}/environments", json={"name": name, "target_base_url": target, **extra}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _secret(client, project_id, name="API_KEY", value=VALUE, environment_id=""):
    response = client.post(
        f"/api/projects/{project_id}/secrets", json={"name": name, "value": value, "environment_id": environment_id}
    )
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------- encryption ----


def test_crypto_round_trip_and_key_id():
    material = base64.b64decode(KEY_A)
    sealed, key_id = crypto.encrypt(VALUE, [material], **SCOPE)
    assert VALUE not in sealed and len(key_id) == 8
    assert key_id == crypto.key_id(material)
    assert crypto.decrypt(sealed, key_id, [material], **SCOPE) == VALUE
    # A fresh nonce every time.
    assert crypto.encrypt(VALUE, [material], **SCOPE)[0] != sealed


def test_wrong_key_cannot_read():
    sealed, key_id = crypto.encrypt(VALUE, [base64.b64decode(KEY_A)], **SCOPE)
    with pytest.raises(crypto.SecretUnreadable):
        crypto.decrypt(sealed, key_id, [base64.b64decode(KEY_B)], **SCOPE)
    with pytest.raises(crypto.SecretUnreadable):  # the right id, the wrong material
        crypto.decrypt(sealed, crypto.key_id(base64.b64decode(KEY_B)), [base64.b64decode(KEY_B)], **SCOPE)
    with pytest.raises(crypto.SecretUnreadable):
        crypto.decrypt("not base64 at all!", key_id, [base64.b64decode(KEY_A)], **SCOPE)


def test_rotation_first_key_encrypts_every_key_decrypts():
    a, b = base64.b64decode(KEY_A), base64.b64decode(KEY_B)
    old, old_id = crypto.encrypt(VALUE, [a], **SCOPE)
    new, new_id = crypto.encrypt(VALUE, [b, a], **SCOPE)
    assert new_id == crypto.key_id(b) != old_id
    assert crypto.decrypt(old, old_id, [b, a], **SCOPE) == VALUE
    assert crypto.decrypt(new, new_id, [b, a], **SCOPE) == VALUE
    with pytest.raises(crypto.SecretUnreadable):  # the old key was dropped too early
        crypto.decrypt(old, old_id, [b], **SCOPE)


@pytest.mark.parametrize(
    "field,other",
    [("org_id", "acme"), ("project_id", "p2"), ("environment_id", ""), ("purpose", "apm"), ("name", "OTHER")],
)
def test_ciphertext_copied_to_another_scope_fails(field, other):
    material = [base64.b64decode(KEY_A)]
    sealed, key_id = crypto.encrypt(VALUE, material, **SCOPE)
    with pytest.raises(crypto.SecretUnreadable):
        crypto.decrypt(sealed, key_id, material, **{**SCOPE, field: other})


def test_configured_keys_parse_and_bad_keys_are_refused(monkeypatch):
    from perfagent import config

    settings = _settings(perfagent_secret_keys=SecretStr(f" {KEY_B} , {KEY_A} "))
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    assert keys.load_keys() == [b"B" * 32, b"A" * 32]
    for bad in ("short", base64.b64encode(b"x" * 16).decode(), f"{KEY_A},,"):
        settings = _settings(perfagent_secret_keys=SecretStr(bad))
        monkeypatch.setattr(config, "get_settings", lambda s=settings: s)
        with pytest.raises(keys.KeysUnavailable) as caught:
            keys.load_keys()
        assert bad.split(",")[0] not in str(caught.value)


def test_managed_without_keys_never_uses_the_key_file(monkeypatch, tmp_path):
    from perfagent import config

    home = tmp_path / "home"
    settings = _settings(perfagent_access_mode="managed", perfagent_home=str(home))
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    with pytest.raises(keys.KeysUnavailable):
        keys.load_keys()
    assert not home.exists()
    assert keys.ready() is False


# ------------------------------------------------------------------- key file ----


def test_local_key_file_is_created_private_and_reused(monkeypatch, tmp_path):
    from perfagent import config

    home = tmp_path / "home"
    settings = _settings(perfagent_home=str(home))
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    first = keys.load_keys()
    path = home / "secret.key"
    assert len(first) == 1 and len(first[0]) == 32
    assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0
    assert stat.S_IMODE(home.stat().st_mode) == 0o700
    assert keys.load_keys() == first


def test_key_file_too_open_is_refused(tmp_path):
    path = tmp_path / "keys" / "secret.key"
    keyfile.load_or_create(path, keys.generate_key_text, keys.check_key_text)
    os.chmod(path, 0o644)
    with pytest.raises((OSError, ValueError)):
        keyfile.load_or_create(path, keys.generate_key_text, keys.check_key_text)


def test_key_file_folder_writable_by_others_is_refused(tmp_path):
    folder = tmp_path / "keys"
    folder.mkdir()
    os.chmod(folder, 0o777)
    with pytest.raises((OSError, ValueError)):
        keyfile.load_or_create(folder / "secret.key", keys.generate_key_text, keys.check_key_text)


def test_key_file_symlink_is_refused(tmp_path):
    folder = tmp_path / "keys"
    folder.mkdir(mode=0o700)
    elsewhere = tmp_path / "elsewhere.key"
    elsewhere.write_bytes(keys.generate_key_text())
    os.chmod(elsewhere, 0o600)
    (folder / "secret.key").symlink_to(elsewhere)
    with pytest.raises((OSError, ValueError)):
        keyfile.load_or_create(folder / "secret.key", keys.generate_key_text, keys.check_key_text)


def test_key_file_with_bad_contents_is_refused(tmp_path):
    folder = tmp_path / "keys"
    folder.mkdir(mode=0o700)
    path = folder / "secret.key"
    path.write_bytes(b"not a key")
    os.chmod(path, 0o600)
    with pytest.raises(ValueError):
        keyfile.load_or_create(path, keys.generate_key_text, keys.check_key_text)


def test_key_file_creation_race_gives_everyone_the_same_key(tmp_path):
    path = tmp_path / "keys" / "secret.key"
    found, errors = [], []
    start = threading.Barrier(8)

    def load():
        try:
            start.wait()
            found.append(keyfile.load_or_create(path, keys.generate_key_text, keys.check_key_text))
        except Exception as error:  # noqa: BLE001
            errors.append(error)

    threads = [threading.Thread(target=load) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert errors == [] and len(found) == 8 and len(set(found)) == 1
    assert sorted(p.name for p in path.parent.iterdir()) == ["secret.key"]  # no temp files left


def test_github_credential_key_still_works_through_the_shared_helper(monkeypatch, tmp_path):
    from cryptography.fernet import Fernet
    from fastapi import HTTPException

    from perfagent.api import github_connection

    path = tmp_path / "gh" / "github-credential.key"
    monkeypatch.setattr(github_connection, "_key_path", lambda: path)
    key = github_connection._credential_key()
    assert Fernet(key).decrypt(Fernet(key).encrypt(b"x")) == b"x"
    assert github_connection._credential_key() == key
    os.chmod(path, 0o640)
    with pytest.raises(HTTPException) as caught:
        github_connection._credential_key()
    assert caught.value.status_code == 503


# ------------------------------------------------------------- local routes ----


def test_environments_create_list_update_delete(local):
    client, _home = local
    project = _project()
    staging = _environment(
        client,
        project,
        extra_origins=["https://login.shop.test/path/ignored"],
        max_users=20,
        max_rps=10,
        production=False,
    )
    assert staging["name"] == "Staging" and staging["extra_origins"] == ["https://login.shop.test"]
    assert staging["max_users"] == 20 and staging["max_rps"] == 10 and staging["production"] is False
    listed = client.get(f"/api/projects/{project}/environments")
    assert listed.status_code == 200 and listed.headers["cache-control"] == "no-store"
    assert [e["name"] for e in listed.json()["environments"]] == ["Staging"]
    # Names are unique ignoring case.
    again = client.post(
        f"/api/projects/{project}/environments", json={"name": "staging", "target_base_url": "https://x.test"}
    )
    assert again.status_code == 409
    changed = client.put(
        f"/api/projects/{project}/environments/{staging['id']}",
        json={"name": "Prod", "target_base_url": "https://shop.test", "production": True},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["production"] is True and changed.json()["max_users"] is None
    assert client.delete(f"/api/projects/{project}/environments/{staging['id']}").status_code == 200
    assert client.get(f"/api/projects/{project}/environments").json()["environments"] == []


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "target_base_url": "https://x.test"},
        {"name": "x" * 41, "target_base_url": "https://x.test"},
        {"name": "Staging", "target_base_url": "ftp://x.test"},
        {"name": "Staging", "target_base_url": "https://user:pw@x.test"},
        {
            "name": "Staging",
            "target_base_url": "https://x.test",
            "extra_origins": [f"https://a{i}.test" for i in range(6)],
        },
        {"name": "Staging", "target_base_url": "https://x.test", "extra_origins": ["not a url"]},
        {"name": "Staging", "target_base_url": "https://x.test", "max_users": 0},
        {"name": "Staging", "target_base_url": "https://x.test", "data_file_id": "missing"},
    ],
)
def test_bad_environments_are_refused(local, body):
    client, _home = local
    project = _project()
    response = client.post(f"/api/projects/{project}/environments", json=body)
    assert response.status_code == 422, response.text
    assert "pw@" not in response.text


def test_environment_delete_is_refused_while_it_has_secrets(local):
    client, _home = local
    project = _project()
    staging = _environment(client, project)
    _secret(client, project, environment_id=staging["id"])
    path = f"/api/projects/{project}/environments/{staging['id']}"
    assert client.delete(path).status_code == 409
    assert client.delete(path + "?with_secrets=true").status_code == 200
    assert client.get(f"/api/projects/{project}/secrets").json()["secrets"] == []


def test_import_browser_presets(local):
    client, _home = local
    project = _project()
    _environment(client, project, name="Staging")
    response = client.post(
        f"/api/projects/{project}/environments/import",
        json={
            "presets": {
                "staging": {"target": "https://other.test"},
                "QA": {"target": "https://qa.shop.test"},
                "Broken": {"target": "javascript:alert(1)"},
            }
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["created"] == ["QA"]
    assert {s["name"] for s in body["skipped"]} == {"staging", "Broken"}
    names = [e["name"] for e in client.get(f"/api/projects/{project}/environments").json()["environments"]]
    assert sorted(names) == ["QA", "Staging"]


def test_secret_set_replace_delete_never_returns_the_value(local):
    client, home = local
    project = _project()
    staging = _environment(client, project)
    created = _secret(client, project, environment_id=staging["id"])
    assert VALUE not in json.dumps(created)
    assert set(created) == {"id", "name", "environment_id", "purpose", "version", "created_at", "updated_at"}
    assert created["version"] == 1 and created["environment_id"] == staging["id"]
    assert (home / "secret.key").exists()
    with get_session() as session:
        row = session.get(m.ProjectSecretRow, created["id"])
        assert VALUE not in row.ciphertext and row.key_id
        assert store.reveal(row) == VALUE
    replaced = client.put(f"/api/projects/{project}/secrets/{created['id']}", json={"value": "new-value-1234"})
    assert replaced.status_code == 200 and replaced.json()["version"] == 2
    assert "new-value-1234" not in replaced.text
    with get_session() as session:
        assert store.reveal(session.get(m.ProjectSecretRow, created["id"])) == "new-value-1234"
    listed = client.get(f"/api/projects/{project}/secrets")
    assert listed.headers["cache-control"] == "no-store"
    assert listed.json()["store"]["ready"] is True
    assert [s["name"] for s in listed.json()["secrets"]] == ["API_KEY"]
    assert VALUE not in listed.text and "new-value-1234" not in listed.text
    # The same name for the same environment is a replace, not a second secret.
    duplicate = client.post(
        f"/api/projects/{project}/secrets",
        json={"name": "API_KEY", "value": VALUE, "environment_id": staging["id"]},
    )
    assert duplicate.status_code == 409 and VALUE not in duplicate.text
    # A project-wide secret of the same name is a different one.
    _secret(client, project, environment_id="")
    assert client.delete(f"/api/projects/{project}/secrets/{created['id']}").status_code == 200
    assert len(client.get(f"/api/projects/{project}/secrets").json()["secrets"]) == 1
    audit = client.get("/api/audit").text
    assert VALUE not in audit and "new-value-1234" not in audit
    assert "secret.set" in audit and "secret.replaced" in audit and "secret.deleted" in audit


@pytest.mark.parametrize(
    "raw",
    [
        json.dumps({"name": "API_KEY", "value": VALUE * 500}),  # over 8000 characters
        json.dumps({"name": "API_KEY", "value": [VALUE]}),
        json.dumps({"name": "API_KEY", "value": {"v": VALUE}}),
        json.dumps({"name": "API_KEY", "value": ""}),
        json.dumps({"name": f"lower_{VALUE}", "value": VALUE}),
        json.dumps({"name": "API_KEY", "value": VALUE, "environment_id": VALUE}),
        json.dumps({"name": "API_KEY", "value": VALUE, "purpose": VALUE}),
        json.dumps(VALUE),
        json.dumps([VALUE]),
        f'{{"name": "API_KEY", "value": "{VALUE}"',  # not JSON
    ],
)
def test_refusals_never_echo_the_value(local, raw):
    client, _home = local
    project = _project()
    for method, path in (
        ("POST", f"/api/projects/{project}/secrets"),
        ("PUT", f"/api/projects/{project}/secrets/{_secret(client, project, name='OTHER')['id']}"),
    ):
        response = client.request(method, path, content=raw, headers={"Content-Type": "application/json"})
        # PUT reads only "value", so a good value with odd other fields is simply stored.
        allowed = (404, 409, 422, 200) if method == "PUT" else (404, 409, 422)
        assert response.status_code in allowed, (method, response.text)
        assert VALUE not in response.text and "s3cr3t" not in response.text


def test_invalid_utf8_is_refused_without_echo(local):
    client, _home = local
    project = _project()
    raw = b'{"name": "API_KEY", "value": "s3cr3t-\xff\xfe-Value"}'
    response = client.post(
        f"/api/projects/{project}/secrets", content=raw, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422 and "s3cr3t" not in response.text


def test_ids_from_another_project_are_not_found(local):
    client, _home = local
    mine, theirs = _project(name="Mine"), _project(name="Theirs")
    env = _environment(client, theirs)
    secret = _secret(client, theirs, environment_id=env["id"])
    assert client.put(f"/api/projects/{mine}/secrets/{secret['id']}", json={"value": "x" * 8}).status_code == 404
    assert client.delete(f"/api/projects/{mine}/secrets/{secret['id']}").status_code == 404
    assert (
        client.put(
            f"/api/projects/{mine}/environments/{env['id']}", json={"name": "A", "target_base_url": "https://a.test"}
        ).status_code
        == 404
    )
    assert client.delete(f"/api/projects/{mine}/environments/{env['id']}").status_code == 404
    # A secret cannot be attached to another project's environment.
    wrong = client.post(
        f"/api/projects/{mine}/secrets", json={"name": "API_KEY", "value": VALUE, "environment_id": env["id"]}
    )
    assert wrong.status_code == 404 and VALUE not in wrong.text
    assert client.get(f"/api/projects/{mine}/secrets").json()["secrets"] == []
    assert client.get("/api/projects/missing/secrets").status_code == 404


def test_ciphertext_moved_to_another_project_cannot_be_read(local):
    client, _home = local
    first, second = _project(name="One"), _project(name="Two")
    original = _secret(client, first)
    copy = _secret(client, second, value="placeholder-value")
    with get_session() as session:
        source = session.get(m.ProjectSecretRow, original["id"])
        target = session.get(m.ProjectSecretRow, copy["id"])
        target.ciphertext, target.key_id = source.ciphertext, source.key_id
        session.commit()
        with pytest.raises(crypto.SecretUnreadable):
            store.reveal(session.get(m.ProjectSecretRow, copy["id"]))


def test_project_delete_removes_environments_and_secrets(local):
    client, _home = local
    project = _project()
    env = _environment(client, project)
    _secret(client, project, environment_id=env["id"])
    _secret(client, project, name="SHARED")
    other = _project(name="Kept")
    _secret(client, other)
    assert client.delete(f"/api/projects/{project}").status_code == 200
    with get_session() as session:
        assert session.scalars(select(m.ProjectEnvironmentRow)).all() == []
        assert [row.project_id for row in session.scalars(select(m.ProjectSecretRow))] == [other]


def test_organization_export_has_no_ciphertext(local):
    client, _home = local
    project = _project()
    _secret(client, project)
    response = client.get("/api/organization/export")
    assert response.status_code == 200
    tables = response.json()["tables"]
    assert tables["project_secrets"] and tables["project_secrets"][0]["name"] == "API_KEY"
    assert "ciphertext" not in tables["project_secrets"][0] and "key_id" not in tables["project_secrets"][0]
    with get_session() as session:
        sealed = session.scalars(select(m.ProjectSecretRow)).one().ciphertext
    assert sealed not in response.text and VALUE not in response.text


def test_rows_of_another_organization_are_invisible(local):
    client, _home = local
    mine = _project()
    acme_project = _project("acme", "Acme")
    with organization("acme"), get_session() as session:
        session.add(
            m.ProjectSecretRow(
                project_id=acme_project, name="ACME_KEY", ciphertext="x", key_id="00000000", created_by="acme"
            )
        )
        session.add(
            m.ProjectEnvironmentRow(
                project_id=acme_project, name="Acme", name_lower="acme", target_base_url="https://acme.test"
            )
        )
        session.commit()
    assert client.get(f"/api/projects/{acme_project}/secrets").status_code == 404
    assert client.get(f"/api/projects/{acme_project}/environments").status_code == 404
    assert client.get(f"/api/projects/{mine}/secrets").json()["secrets"] == []
    with unscoped(), get_session() as session:
        assert len(session.scalars(select(m.ProjectSecretRow)).all()) == 1


# ------------------------------------------------------------ hosted routes ----


def _hosted_client(monkeypatch, **settings_overrides):
    from perfagent import config
    from perfagent.api import access

    settings = _settings(
        perfagent_access_mode="managed",
        perfagent_gateway_secret=SecretStr(GATEWAY_SECRET),
        perfagent_workspace_members={"founder"},
        **settings_overrides,
    )
    monkeypatch.setattr(access, "get_settings", lambda: settings)
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    from perfagent.api.app import app

    return TestClient(app)


def _caller(client):
    def call(method, path, who, org=None, email=None, **kwargs):
        headers = {
            "X-PerfAgent-Gateway-Secret": GATEWAY_SECRET,
            "X-PerfAgent-Subject": who,
            "X-PerfAgent-Assurance": "mfa",
        }
        if org:
            headers["X-PerfAgent-Org"] = org
        if email:
            headers["X-PerfAgent-Email"] = email
        return client.request(method, path, headers=headers, **kwargs)

    return call


def test_hosted_only_admins_write_and_viewers_read(monkeypatch, tmp_path):
    with _hosted_client(
        monkeypatch, perfagent_secret_keys=SecretStr(KEY_A), perfagent_home=str(tmp_path / "home")
    ) as client:
        call = _caller(client)
        acme = _new_org(call)
        _join(call, acme, "ada@example.com", "admin", "ada")
        _join(call, acme, "mo@example.com", "member", "mo")
        _join(call, acme, "vi@example.com", "viewer", "vi")
        project = _project(acme)
        secrets_path = f"/api/projects/{project}/secrets"
        env_path = f"/api/projects/{project}/environments"
        body = {"name": "API_KEY", "value": VALUE}
        env_body = {"name": "Staging", "target_base_url": "https://staging.shop.test"}

        viewer = call("POST", secrets_path, "vi", acme, json=body)
        assert viewer.status_code == 404 and VALUE not in viewer.text
        assert call("POST", env_path, "vi", acme, json=env_body).status_code == 404
        member = call("POST", secrets_path, "mo", acme, json=body)
        assert member.status_code == 403 and VALUE not in member.text
        assert call("POST", env_path, "mo", acme, json=env_body).status_code == 403

        admin = call("POST", secrets_path, "ada", acme, json=body)
        assert admin.status_code == 200, admin.text
        assert call("POST", env_path, "founder", acme, json=env_body).status_code == 200
        secret_id = admin.json()["id"]
        assert call("PUT", f"{secrets_path}/{secret_id}", "mo", acme, json={"value": "y" * 8}).status_code == 403
        assert call("DELETE", f"{secrets_path}/{secret_id}", "mo", acme).status_code == 403

        for who in ("vi", "mo"):
            listed = call("GET", secrets_path, who, acme)
            assert listed.status_code == 200 and [s["name"] for s in listed.json()["secrets"]] == ["API_KEY"]
            assert VALUE not in listed.text
            assert call("GET", env_path, who, acme).status_code == 200
        # The key came from PERFAGENT_SECRET_KEYS; no key file was written.
        assert not (tmp_path / "home").exists()

        # Another organization cannot see acme's project or rows.
        other = _new_org(call, slug="other")
        assert call("GET", secrets_path, "founder", other).status_code == 404
        assert call("DELETE", f"{secrets_path}/{secret_id}", "founder", other).status_code == 404


def test_hosted_without_keys_starts_and_refuses_secret_writes(monkeypatch, tmp_path):
    home = tmp_path / "home"
    with _hosted_client(monkeypatch, perfagent_home=str(home)) as client:
        call = _caller(client)
        assert call("GET", "/api/health", "founder").status_code == 200
        project = _project("local")
        refused = call("POST", f"/api/projects/{project}/secrets", "founder", json={"name": "API_KEY", "value": VALUE})
        assert refused.status_code == 503 and VALUE not in refused.text
        listed = call("GET", f"/api/projects/{project}/secrets", "founder")
        assert listed.status_code == 200 and listed.json()["store"]["ready"] is False
        # Environments hold no secret values, so they still work.
        made = call(
            "POST",
            f"/api/projects/{project}/environments",
            "founder",
            json={"name": "Staging", "target_base_url": "https://staging.shop.test"},
        )
        assert made.status_code == 200
    assert not home.exists()


# ------------------------------------------------------------------ migration ----


def test_migration_scrubs_draft_client_secrets_and_downgrades(tmp_path):
    import sqlalchemy as sa
    from alembic import command

    from perfagent.db import migrate

    engine = sa.create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}")
    plain = {"model": {"auth": {"type": "oauth2_client_credentials", "client_secret": VALUE}, "name": "x"}}
    nested = {"draft": {"plan": {"auth": {"client_secret": VALUE}}}, "auth": {"client_secret": ""}}
    reference = {"model": {"auth": {"client_secret": "${secret:CLIENT_SECRET}"}}}
    other = {"model": {"headers": {"client_secret": "not an auth block"}}}

    def bypass_row_security(conn):
        # The rows are seeded and read below the app layer, so on PostgreSQL this uses the same
        # row-level security bypass the migrations use (db/migrate.py). SQLite has no policies.
        if conn.dialect.name == "postgresql":
            conn.execute(sa.text("SELECT set_config('perfagent.org_bypass', 'on', false)"))

    with engine.connect() as conn:
        command.upgrade(migrate.alembic_config(conn), "0028_share_links")
        bypass_row_security(conn)
        conn.execute(
            sa.text(
                "INSERT INTO projects (id, org_id, created_at, name, description, settings_json)"
                " VALUES ('p1', 'local', '2026-12-01 00:00:00', 'Shop', '', '{}')"
            )
        )
        for key, payload in (("a", plain), ("b", nested), ("c", reference), ("d", other)):
            conn.execute(
                sa.text(
                    "INSERT INTO workspace_drafts (org_id, project_id, draft_key, payload_json)"
                    " VALUES ('local', 'p1', :key, :payload)"
                ),
                {"key": key, "payload": json.dumps(payload)},
            )
        conn.execute(
            sa.text(
                "INSERT INTO workspace_drafts (org_id, project_id, draft_key, payload_json)"
                " VALUES ('local', 'p1', 'broken', 'not json')"
            )
        )
        conn.commit()
    migrate.prepare_database(engine)
    tables = set(sa.inspect(engine).get_table_names())
    assert {"project_environments", "project_secrets"} <= tables
    with engine.connect() as conn:
        bypass_row_security(conn)
        drafts = dict(conn.execute(sa.text("SELECT draft_key, payload_json FROM workspace_drafts")).all())
    assert VALUE not in "".join(drafts.values())
    assert json.loads(drafts["a"])["model"]["auth"]["client_secret"] == "${kept:client_secret}"
    assert json.loads(drafts["a"])["model"]["name"] == "x"
    assert json.loads(drafts["b"])["draft"]["plan"]["auth"]["client_secret"] == "${kept:client_secret}"
    assert json.loads(drafts["b"])["auth"]["client_secret"] == ""
    assert json.loads(drafts["c"]) == reference
    assert json.loads(drafts["d"]) == other
    assert drafts["broken"] == "not json"

    with engine.connect() as conn:
        command.downgrade(migrate.alembic_config(conn), "0028_share_links")
        conn.commit()
    tables = set(sa.inspect(engine).get_table_names())
    assert "project_environments" not in tables and "project_secrets" not in tables
    migrate.prepare_database(engine)  # and back up again
    assert {"project_environments", "project_secrets"} <= set(sa.inspect(engine).get_table_names())
    engine.dispose()

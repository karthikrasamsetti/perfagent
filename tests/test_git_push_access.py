"""Saved Git push access: stored sealed, never returned, used only for the project's repository."""

from __future__ import annotations

import json
import subprocess

import httpx
import pytest

from perfagent.gitexport import GitTarget, PublishResult, publish
from perfagent.gitexport.publisher import GitAuthError, GitPublishError, _failure, normalise_repo_url
from tests.test_git_export import _builder, _model, api, bare_repo  # noqa: F401  (pytest fixtures)

TOKEN = "glpat-SAVED_PUSH_TOKEN_0123456789"
OTHER = "ghp_ONE_TIME_TOKEN_9876543210"
REPO = "https://github.com/Example/Perf.git"


@pytest.fixture()
def key(tmp_path, monkeypatch):
    from perfagent.api import github_connection

    monkeypatch.setattr(github_connection, "_key_path", lambda: tmp_path / "keys" / "key")


@pytest.fixture()
def github(monkeypatch):
    """Fake GitHub API for git_push_access: answers GET /repos/{repo} with given permissions."""
    from perfagent.api import git_push_access

    state = {"permissions": {"pull": True, "push": True}, "status": 200, "calls": []}

    def request(method, url, headers=None, **_kwargs):
        state["calls"].append((method, url, headers["Authorization"]))
        request = httpx.Request(method, url)
        return httpx.Response(
            state["status"], request=request, json={"full_name": "Example/Perf", "permissions": state["permissions"]}
        )

    monkeypatch.setattr(git_push_access.httpx, "request", request)
    return state


def _project(client, repo_url=REPO, name="Push project"):
    response = client.post("/api/projects", json={"name": name, "repo_url": repo_url})
    assert response.status_code == 200, response.text
    return response.json()["project_id"]


def _script_in(client, project_id):
    from tests.test_api import _plan_body

    plan = client.post("/api/plan", json=_plan_body()).json()["plan_id"]
    assert client.put(f"/api/plans/{plan}/project", json={"project_id": project_id}).status_code == 200
    return client.post(f"/api/plan/{plan}/generate", json={"tool": "k6"}).json()["script_id"]


def _settings(project_id):
    from perfagent.db import get_session
    from perfagent.db.models import ProjectRow

    with get_session() as session:
        return json.loads(session.get(ProjectRow, project_id).settings_json)


def _write(project_id, **values):
    from perfagent.db import get_session
    from perfagent.db.models import ProjectRow

    with get_session() as session:
        row = session.get(ProjectRow, project_id)
        settings = json.loads(row.settings_json)
        settings.update(values)
        row.settings_json = json.dumps(settings)
        session.commit()


def _sealed(token):
    from perfagent.api import git_push_access

    return git_push_access._seal(token)


def _everything(client, project_id):
    """Every response that could show project settings, joined."""
    return " ".join(
        [
            client.get("/api/projects").text,
            client.get(f"/api/projects/{project_id}/dashboard").text,
            client.get(f"/api/projects/{project_id}/git-push").text,
            client.get("/api/audit").text,
        ]
    )


@pytest.fixture()
def pushes(monkeypatch, tmp_path):
    """Replace the real push: record the target and build the framework locally."""
    from perfagent.api import export_routes

    class Seen(list):
        fake = None

    seen = Seen()

    def fake_publish(target, build, message):
        seen.append((target, message))
        if isinstance(fake_publish.error, Exception):
            raise fake_publish.error
        work = tmp_path / f"build{len(seen)}"
        work.mkdir()
        return PublishResult(target.repo_url, target.branch, "c" * 40, True, build(work))

    fake_publish.error = None
    monkeypatch.setattr(export_routes, "publish", fake_publish)
    seen.fake = fake_publish
    return seen


def _export(client, script_id, **body):
    return client.post(f"/api/scripts/{script_id}/export/git", json={"framework_name": "fw", "test_name": "t", **body})


# ------------------------------------------------------------------ saving


def test_save_read_and_remove_github_push_access(api, key, github):
    project = _project(api)
    path = f"/api/projects/{project}/git-push"
    empty = {
        "repo_url": REPO,
        "saved": False,
        "checked_at": None,
        "via": None,
        "push_checked": False,
        "method": None,
    }
    assert api.get(path).json() == empty

    saved = api.put(path, json={"token": TOKEN})
    assert saved.status_code == 200, saved.text
    assert saved.headers["cache-control"] == "no-store"
    body = saved.json()
    assert body["saved"] and body["via"] == "saved" and body["push_checked"] and body["checked_at"]
    assert body["method"] == "token"
    assert body["repo_url"] == REPO and set(body) == set(empty)
    assert github["calls"] == [("GET", "https://api.github.com/repos/Example/Perf", f"Bearer {TOKEN}")]

    stored = _settings(project)["git_push"]
    assert TOKEN not in json.dumps(stored) and stored["host"] == "github.com" and stored["repo_url"] == REPO
    assert set(stored) == {"repo_url", "host", "sealed_token", "saved_at", "checked_at", "push_checked"}
    got = api.get(path)
    assert got.json() == body and got.headers["cache-control"] == "no-store"
    everything = _everything(api, project)
    assert TOKEN not in everything and "sealed_token" not in everything and 'git_push"' not in everything
    assert "git.push_access_saved" in everything

    removed = api.delete(path)
    assert removed.status_code == 200 and removed.json() == empty
    assert removed.headers["cache-control"] == "no-store"
    assert "git_push" not in _settings(project)
    events = api.get("/api/audit").text
    assert "git.push_access_removed" in events and TOKEN not in events


def test_save_rejects_tokens_without_echo(api, key, github):
    project = _project(api)
    path = f"/api/projects/{project}/git-push"
    for bad in ({"token": TOKEN + " x"}, {"token": "short"}, {"token": TOKEN + "\n"}, {"tok": TOKEN}, [TOKEN]):
        response = api.put(path, json=bad)
        assert response.status_code == 422 and TOKEN not in response.text
    assert api.put(path, content=b"not json").status_code == 422
    assert not github["calls"]

    github["permissions"] = {"pull": True, "push": False}
    response = api.put(path, json={"token": TOKEN})
    assert response.status_code == 403 and TOKEN not in response.text
    assert response.json()["detail"] == "This token can read the repository but cannot push to it."
    github["status"] = 401
    response = api.put(path, json={"token": TOKEN})
    assert response.status_code == 403 and TOKEN not in response.text
    assert response.json()["detail"] == "The token was refused. Check it can push to this repository."
    assert "git_push" not in _settings(project)


def test_save_needs_an_https_project_repository(api, key, github):
    none = _project(api, repo_url="", name="No repo")
    response = api.put(f"/api/projects/{none}/git-push", json={"token": TOKEN})
    assert response.status_code == 400 and "repository URL" in response.json()["detail"]
    ssh = _project(api, repo_url="git@github.com:example/perf.git", name="SSH repo")
    response = api.put(f"/api/projects/{ssh}/git-push", json={"token": TOKEN})
    assert response.status_code == 400 and "https://" in response.json()["detail"]
    assert not github["calls"]
    assert api.put("/api/projects/missing/git-push", json={"token": TOKEN}).status_code == 404


def test_other_hosts_need_the_allow_list_and_record_read_only(api, key, monkeypatch):
    from perfagent import config
    from perfagent.api import git_push_access

    project = _project(api, repo_url="https://GitLab.Example.com/team/perf.git")
    path = f"/api/projects/{project}/git-push"
    response = api.put(path, json={"token": TOKEN})
    assert response.status_code == 400 and "GIT_ALLOWED_HOSTS" in response.json()["detail"]

    monkeypatch.setenv("GIT_ALLOWED_HOSTS", "gitlab.example.com")
    config.get_settings.cache_clear()
    checked = []

    def read_only(target):
        checked.append(target.token)
        return False

    monkeypatch.setattr(git_push_access, "check_push_access", read_only)
    response = api.put(path, json={"token": TOKEN})
    assert response.status_code == 200 and response.json()["push_checked"] is False and checked == [TOKEN]
    assert _settings(project)["git_push"]["host"] == "gitlab.example.com"

    def refused(target):
        raise GitAuthError(f"git push failed: Authentication failed for {target.repo_url}")

    monkeypatch.setattr(git_push_access, "check_push_access", refused)
    response = api.put(path, json={"token": TOKEN})
    assert response.status_code == 403 and TOKEN not in response.text
    config.get_settings.cache_clear()


# ------------------------------------------------------------------ project settings


def test_project_save_keeps_push_access_until_the_repository_changes(api, key, github):
    project = _project(api)
    assert api.put(f"/api/projects/{project}/git-push", json={"token": TOKEN}).status_code == 200
    same = api.put(
        f"/api/projects/{project}", json={"name": "Push project", "repo_url": "https://GITHUB.com/Example/Perf/"}
    )
    assert same.status_code == 200 and "git_push" not in same.json() and TOKEN not in same.text
    assert "git_push" in _settings(project)
    assert api.get(f"/api/projects/{project}/git-push").json()["saved"] is True

    moved = api.put(f"/api/projects/{project}", json={"name": "Push project", "repo_url": "https://github.com/o/new"})
    assert moved.status_code == 200
    assert "git_push" not in _settings(project)
    assert api.get(f"/api/projects/{project}/git-push").json()["saved"] is False


@pytest.mark.parametrize(
    "a,b",
    [
        ("https://GitHub.com/o/r.git", "https://github.com/o/r"),
        ("https://github.com/o/r/", "https://github.com/o/r.git/"),
        ("git@GitHub.com:o/r.git", "git@github.com:o/r"),
    ],
)
def test_repository_urls_compare_after_normalising(a, b):
    assert normalise_repo_url(a) == normalise_repo_url(b)


def test_repository_path_case_is_kept():
    assert normalise_repo_url("https://gitlab.com/Team/R") != normalise_repo_url("https://gitlab.com/team/r")


# ------------------------------------------------------------------ export


def test_credential_order_one_time_then_saved_then_connection(api, key, github, pushes):
    project = _project(api)
    script = _script_in(api, project)

    response = _export(api, script)
    assert response.status_code == 400
    assert response.json()["detail"] == (
        "This project has no saved push access. Save it in Project settings or enter a one-time token."
    )

    # GitHub token connection for the same repository, push checked on first use.
    _write(project, github_connection={"repository": "example/perf", "sealed_token": _sealed(OTHER)})
    github["permissions"] = {"push": False}
    assert _export(api, script).status_code == 400
    assert api.get(f"/api/projects/{project}/git-push").json()["via"] is None
    github["permissions"] = {"push": True}
    response = _export(api, script)
    assert response.status_code == 200, response.text
    assert pushes[-1][0].token == OTHER
    assert _settings(project)["github_connection"]["push"] is True
    status = api.get(f"/api/projects/{project}/git-push").json()
    assert status["via"] == "github_connection" and status["saved"] is False and status["push_checked"]
    calls = len(github["calls"])
    assert _export(api, script).status_code == 200 and len(github["calls"]) == calls  # checked once

    # Saved push access beats the connection.
    _write(project, git_push={"repo_url": REPO, "sealed_token": _sealed(TOKEN), "push_checked": True})
    assert _export(api, script).status_code == 200 and pushes[-1][0].token == TOKEN
    # A one-time token beats both.
    assert _export(api, script, git_token="glpat-one-time-0123456789").status_code == 200
    assert pushes[-1][0].token == "glpat-one-time-0123456789"
    everything = _everything(api, project)
    assert TOKEN not in everything and OTHER not in everything


def test_saved_access_is_never_used_for_another_repository(api, key, github, pushes):
    project = _project(api)
    script = _script_in(api, project)
    _write(project, git_push={"repo_url": REPO, "sealed_token": _sealed(TOKEN), "push_checked": True})

    response = _export(api, script, repo_url="https://github.com/someone/else.git")
    assert response.status_code == 409 and TOKEN not in response.text
    assert response.json()["detail"] == (
        "Saved push access is for github.com/Example/Perf.git. Enter a one-time token to push elsewhere."
    )
    assert not pushes
    # The same repository written differently still matches.
    assert _export(api, script, repo_url="https://github.com/Example/Perf/").status_code == 200
    # Another repository with a one-time token is fine.
    assert _export(api, script, repo_url="https://github.com/someone/else.git", git_token=OTHER).status_code == 200
    assert pushes[-1][0].token == OTHER


def test_connection_for_another_repository_is_not_used(api, key, github, pushes):
    project = _project(api)
    script = _script_in(api, project)
    _write(project, github_connection={"repository": "other/repo", "sealed_token": _sealed(OTHER), "push": True})
    response = _export(api, script)
    assert response.status_code == 409 and "github.com/other/repo" in response.json()["detail"]
    assert OTHER not in response.text and not pushes


def test_unreadable_saved_access_has_a_git_message(api, key, github, pushes):
    project = _project(api)
    script = _script_in(api, project)
    _write(project, git_push={"repo_url": REPO, "sealed_token": "not-a-fernet-token", "push_checked": True})
    response = _export(api, script)
    assert response.status_code == 503
    assert "saved push access" in response.json()["detail"] and "GitHub" not in response.json()["detail"]


def test_refused_credentials_map_to_409_and_are_audited(api, key, github, pushes):
    project = _project(api)
    script = _script_in(api, project)
    _write(project, git_push={"repo_url": REPO, "sealed_token": _sealed(TOKEN), "push_checked": True})
    pushes.fake.error = GitAuthError("git push failed: remote: Permission denied to example. 403")
    response = _export(api, script)
    assert response.status_code == 409 and response.json()["detail"] == (
        "Saved push access no longer works. Replace it in Project settings or enter a one-time token."
    )
    response = _export(api, script, git_token=OTHER)
    assert response.status_code == 409
    assert response.json()["detail"] == "The token was refused. Check it can push to this repository."
    assert "git_push" in _settings(project)  # not deleted automatically
    events = [e for e in api.get("/api/audit").json()["events"] if e["action"] == "git.push_auth_failed"]
    assert len(events) == 2 and all("github.com/Example/Perf" in e["summary"] for e in events)
    assert TOKEN not in str(events) and OTHER not in str(events)
    pushes.fake.error = GitPublishError("git push failed: network down")
    assert _export(api, script).status_code == 502


# ------------------------------------------------------------------ this computer's Git sign-in

GITLAB = "https://gitlab.example.com/team/perf.git"
MACHINE_REFUSED = (
    "This computer is not signed in to gitlab.example.com with access to gitlab.example.com/team/perf.git. "
    "Sign in with Git once (for example run git push in a terminal, or sign in with Git Credential Manager), "
    "then check again."
)


@pytest.fixture()
def machine_check(monkeypatch):
    """Replace the dry-run push of the machine check: record targets, answer state["result"]."""
    from perfagent.api import git_push_access

    state = {"result": True, "targets": []}

    def check(target):
        state["targets"].append(target)
        if isinstance(state["result"], Exception):
            raise state["result"]
        return state["result"]

    monkeypatch.setattr(git_push_access, "check_push_access", check)
    return state


def _machine(repo_url=GITLAB):
    return {"method": "machine", "repo_url": repo_url, "host": "gitlab.example.com", "push_checked": True}


def test_save_this_computers_git_signin(api, key, github, machine_check):
    project = _project(api, repo_url=GITLAB)
    path = f"/api/projects/{project}/git-push"
    saved = api.put(path, json={"method": "machine"})
    assert saved.status_code == 200, saved.text
    assert saved.headers["cache-control"] == "no-store"
    body = saved.json()
    assert body["via"] == "machine" and body["method"] == "machine" and body["saved"] is True
    assert body["push_checked"] is True and body["checked_at"] and body["repo_url"] == GITLAB
    assert api.get(path).json() == body
    (target,) = machine_check["targets"]
    assert target.token == "" and target.use_machine_credentials is True and target.repo_url == GITLAB
    stored = _settings(project)["git_push"]
    assert set(stored) == {"method", "repo_url", "host", "checked_at", "push_checked"}
    assert stored["method"] == "machine" and stored["host"] == "gitlab.example.com"
    events = api.get("/api/audit").text
    assert "Set pushes to use this computer's Git sign-in for gitlab.example.com/team/perf.git" in events
    assert not github["calls"]  # no GitHub API call, and no GIT_ALLOWED_HOSTS needed

    # SSH repositories use the machine's SSH key.
    ssh = _project(api, repo_url="git@github.com:example/perf.git", name="SSH repo")
    response = api.put(f"/api/projects/{ssh}/git-push", json={"method": "machine"})
    assert response.status_code == 200 and response.json()["via"] == "machine"
    assert machine_check["targets"][-1].use_machine_credentials is True


def test_machine_signin_that_cannot_push_is_not_saved(api, key, machine_check):
    project = _project(api, repo_url=GITLAB)
    path = f"/api/projects/{project}/git-push"
    machine_check["result"] = False
    response = api.put(path, json={"method": "machine"})
    assert response.status_code == 400 and response.json()["detail"] == (
        "This computer can read gitlab.example.com/team/perf.git but its Git sign-in cannot push to it."
    )
    machine_check["result"] = GitAuthError("git push failed: could not read Username: terminal prompts disabled")
    response = api.put(path, json={"method": "machine"})
    assert response.status_code == 400 and response.json()["detail"] == MACHINE_REFUSED
    machine_check["result"] = GitPublishError("git push timed out after 60s")
    response = api.put(path, json={"method": "machine"})
    assert response.status_code == 502 and response.json()["detail"] == (
        "PerfAgent could not reach gitlab.example.com/team/perf.git to check this computer's Git sign-in."
    )
    assert "git_push" not in _settings(project)
    assert api.put(path, json={"method": "browser"}).status_code == 422
    no_repo = _project(api, repo_url="", name="No repo")
    assert api.put(f"/api/projects/{no_repo}/git-push", json={"method": "machine"}).status_code == 400


def test_machine_signin_is_refused_in_a_managed_workspace(hosted, machine_check):
    from tests.test_org_members import _new_org

    org = _new_org(hosted)
    response = hosted("PUT", "/api/projects/any/git-push", "founder", org, json={"method": "machine"})
    assert response.status_code == 403
    assert not machine_check["targets"]


def test_machine_signin_is_never_stored_when_not_local(api, key, machine_check, monkeypatch):
    from fastapi import HTTPException

    from perfagent.api import git_push_access

    project = _project(api, repo_url=GITLAB)
    monkeypatch.setattr(git_push_access, "machine_signin_allowed", lambda: False)
    with pytest.raises(HTTPException) as error:
        git_push_access._save(project, None)
    assert error.value.status_code == 403 and not machine_check["targets"]
    assert "git_push" not in _settings(project)


def test_export_pushes_with_this_computers_git_signin(api, key, pushes):
    from perfagent.gitexport.publisher import _git_env

    project = _project(api, repo_url=GITLAB)
    script = _script_in(api, project)
    _write(project, git_push=_machine())
    response = _export(api, script)
    assert response.status_code == 200, response.text
    target = pushes[-1][0]
    assert target.token == "" and target.use_machine_credentials is True
    env = _git_env(target)
    assert "credential.helper" not in [v for k, v in env.items() if k.startswith("GIT_CONFIG_KEY_")]
    assert env["GIT_TERMINAL_PROMPT"] == "0" and env["GCM_INTERACTIVE"] == "never"
    # A one-time token still wins and blanks the helper.
    assert _export(api, script, git_token=OTHER).status_code == 200
    assert pushes[-1][0].token == OTHER and _git_env(pushes[-1][0])["GIT_CONFIG_KEY_1"] == "credential.helper"
    # Another repository is refused, never pushed with the machine's sign-in.
    response = _export(api, script, repo_url="https://gitlab.example.com/team/other.git")
    assert response.status_code == 409 and "gitlab.example.com/team/perf.git" in response.json()["detail"]


def test_refused_machine_signin_maps_to_409(api, key, pushes):
    project = _project(api, repo_url=GITLAB)
    script = _script_in(api, project)
    _write(project, git_push=_machine())
    pushes.fake.error = GitAuthError("git push failed: Authentication failed for 'https://gitlab.example.com/'")
    response = _export(api, script)
    assert response.status_code == 409 and response.json()["detail"] == (
        "This computer's Git sign-in was refused for gitlab.example.com/team/perf.git. Sign in again, "
        "choose a token in Project settings, or enter a one-time token."
    )
    events = [e for e in api.get("/api/audit").json()["events"] if e["action"] == "git.push_auth_failed"]
    assert events and "this computer's Git sign-in" in events[0]["summary"]


def test_machine_signin_is_ignored_when_not_local(api, key, pushes, monkeypatch):
    from perfagent.api import git_push_access

    project = _project(api, repo_url=GITLAB)
    script = _script_in(api, project)
    _write(project, git_push=_machine())
    monkeypatch.setattr(git_push_access, "machine_signin_allowed", lambda: False)
    response = _export(api, script)
    assert response.status_code == 400 and "no saved push access" in response.json()["detail"]
    assert not pushes


def test_repository_change_forgets_machine_signin(api, key):
    project = _project(api, repo_url=GITLAB)
    _write(project, git_push=_machine())
    assert api.get(f"/api/projects/{project}/git-push").json()["via"] == "machine"
    moved = api.put(
        f"/api/projects/{project}", json={"name": "Push project", "repo_url": "https://gitlab.example.com/o/n"}
    )
    assert moved.status_code == 200 and "git_push" not in _settings(project)
    status = api.get(f"/api/projects/{project}/git-push").json()
    assert status["via"] is None and status["method"] is None and status["saved"] is False


def test_tokenless_git_without_opt_in_never_uses_the_credential_helper(monkeypatch):
    from perfagent.gitexport.publisher import _git_env

    monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
    monkeypatch.delenv("GIT_SSH", raising=False)
    env = _git_env(GitTarget(repo_url=GITLAB))
    assert env["GIT_CONFIG_COUNT"] == "1"
    assert (env["GIT_CONFIG_KEY_0"], env["GIT_CONFIG_VALUE_0"]) == ("credential.helper", "")
    opted = _git_env(GitTarget(repo_url=GITLAB, use_machine_credentials=True))
    assert "GIT_CONFIG_COUNT" not in opted and opted["GIT_TERMINAL_PROMPT"] == "0"
    assert opted["GCM_INTERACTIVE"] == "never"


def test_ssh_never_prompts_and_needs_the_machine_opt_in(monkeypatch):
    from perfagent.gitexport import ExportError, publisher
    from perfagent.gitexport.publisher import _git_env, validate_target

    monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
    monkeypatch.delenv("GIT_SSH", raising=False)
    monkeypatch.setattr(publisher, "_user_ssh_command", lambda: False)
    ssh = "git@github.com:example/perf.git"
    assert _git_env(GitTarget(repo_url=ssh, use_machine_credentials=True))["GIT_SSH_COMMAND"] == (
        "ssh -o BatchMode=yes"
    )
    # A core.sshCommand in the user's gitconfig (say, to pick a key) is not overridden.
    monkeypatch.setattr(publisher, "_user_ssh_command", lambda: True)
    assert "GIT_SSH_COMMAND" not in _git_env(GitTarget(repo_url=ssh, use_machine_credentials=True))
    monkeypatch.setattr(publisher, "_user_ssh_command", lambda: False)
    monkeypatch.setenv("GIT_SSH_COMMAND", "ssh -i ~/.ssh/work")
    assert _git_env(GitTarget(repo_url=ssh, use_machine_credentials=True))["GIT_SSH_COMMAND"] == "ssh -i ~/.ssh/work"
    validate_target(GitTarget(repo_url=ssh, use_machine_credentials=True))
    with pytest.raises(ExportError, match="SSH"):
        validate_target(GitTarget(repo_url=ssh))


def test_machine_push_check_works_on_a_real_repository(bare_repo):  # noqa: F811
    from perfagent.gitexport.publisher import check_push_access

    target = GitTarget(repo_url=f"file://{bare_repo}", allow_local=True, use_machine_credentials=True)
    assert check_push_access(target) is True


# ------------------------------------------------------------------ commit message


def test_custom_commit_message_reaches_the_commit(api, bare_repo):  # noqa: F811
    project = _project(api, repo_url=f"file://{bare_repo}")
    script = _script_in(api, project)
    response = _export(api, script, commit_message="  perf: checkout peak\n\nFirst line kept.\t \n")
    assert response.status_code == 200, response.text
    log = subprocess.run(
        ["git", "--git-dir", str(bare_repo), "log", "-1", "--format=%B", "main"], capture_output=True, text=True
    ).stdout
    assert log.strip() == "perf: checkout peak\n\nFirst line kept."


def test_blank_commit_message_falls_back_to_the_default(api, bare_repo):  # noqa: F811
    project = _project(api, repo_url=f"file://{bare_repo}")
    script = _script_in(api, project)
    assert _export(api, script, commit_message=" \n ").status_code == 200
    log = subprocess.run(
        ["git", "--git-dir", str(bare_repo), "log", "-1", "--format=%s", "main"], capture_output=True, text=True
    ).stdout
    assert log.startswith("perf(fw): add/update test 't' (plan ")


@pytest.mark.parametrize("message", ["bad\x00nul", "bell\x07", "escape\x1b[31m", "c1\x9b"])
def test_commit_message_rejects_control_characters(api, pushes, message):
    script = _script_in(api, _project(api))
    response = _export(api, script, commit_message=message, git_token=OTHER)
    assert response.status_code == 400 and OTHER not in response.text
    assert response.json()["detail"] == "The commit message can't contain control characters."
    assert not pushes


def test_overlong_commit_message_is_rejected_without_echoing_the_token(api, pushes):
    script = _script_in(api, _project(api))
    response = _export(api, script, commit_message="x" * 2001, git_token=OTHER)
    assert response.status_code == 422 and OTHER not in response.text and not pushes


# ------------------------------------------------------------------ publisher


@pytest.mark.parametrize(
    "stderr",
    [
        "remote: Permission denied to someone.",
        "fatal: Authentication failed for 'https://example/'",
        "fatal: unable to access 'https://h/': The requested URL returned error: 403",
        "fatal: could not read Username for 'https://h': terminal prompts disabled",
    ],
)
def test_auth_failures_are_typed(stderr):
    assert isinstance(_failure(f"git push failed: {stderr}"), GitAuthError)


def test_other_failures_are_not_auth_errors():
    error = _failure("git push failed: Could not resolve host: example")
    assert isinstance(error, GitPublishError) and not isinstance(error, GitAuthError)


def test_refused_push_raises_git_auth_error(bare_repo):  # noqa: F811
    hook = bare_repo / "hooks" / "pre-receive"
    hook.write_bytes(b"#!/bin/sh\necho 'Permission denied for this credential' >&2\nexit 1\n")
    hook.chmod(0o755)
    target = GitTarget(repo_url=f"file://{bare_repo}", allow_local=True)
    with pytest.raises(GitAuthError):
        publish(target, _builder("checkout", _model()), "perf: test")


def test_push_access_check_uses_a_dry_run(bare_repo):  # noqa: F811
    from perfagent.gitexport.publisher import check_push_access

    before = subprocess.run(["git", "--git-dir", str(bare_repo), "show-ref"], capture_output=True, text=True).stdout
    assert check_push_access(GitTarget(repo_url=f"file://{bare_repo}", allow_local=True)) is True
    after = subprocess.run(["git", "--git-dir", str(bare_repo), "show-ref"], capture_output=True, text=True).stdout
    assert before == after  # nothing was pushed
    with pytest.raises(GitPublishError):
        check_push_access(GitTarget(repo_url=f"file://{bare_repo}-missing", allow_local=True))

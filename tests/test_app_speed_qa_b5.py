"""Speed fixes from the 22 Dec 2026 QA (area F): compressed responses, list routes with a
fixed number of queries, a cached schema head, uploads parsed off the event loop, and a
chat checkpoint file that follows the configured SQLite database."""

from __future__ import annotations

import asyncio
import gzip
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from perfagent.api import app as app_module
from perfagent.api.app import _SPA_DIR, app
from perfagent.db import PlanRow, RunResultRow, ScriptRow, get_session
from perfagent.db.models import ProjectRow, ReleasePolicyRow

_QUERIES = re.compile(r'desc="(\d+) queries"')


def _queries(response) -> int:
    """Database queries the request made, read from its Server-Timing header."""
    return int(_QUERIES.search(response.headers["server-timing"]).group(1))


def _seed(count: int, *, prefix: str) -> None:
    """`count` projects, each with two tests (one with scripts), saved runs and a release policy."""
    start = datetime(2026, 1, 1)
    with get_session() as s:
        for index in range(count):
            project = f"{prefix}p{index}"
            s.add(ProjectRow(id=project, name=f"Project {prefix}{index}", settings_json="{}"))
            for test in range(2):
                plan = f"{project}t{test}"
                s.add(
                    PlanRow(
                        id=plan,
                        project_id=project,
                        target_base_url="https://shop.test",
                        goal="g",
                        load_model_json=json.dumps({"test_name": f"Test {test}"}),
                    )
                )
                s.flush()
                if test:
                    continue
                s.add_all(ScriptRow(plan_id=plan, tool="k6", filename=f"s{n}.js", content="//") for n in range(2))
                for run in range(2):
                    s.add(
                        RunResultRow(
                            id=f"{plan}r{run}",
                            plan_id=plan,
                            verdict="pass" if run else "fail",
                            created_at=start + timedelta(minutes=index * 10 + run),
                            report_json=json.dumps({"status": "finished", "execution": {"environment": ""}}),
                        )
                    )
                s.flush()
                s.add(
                    ReleasePolicyRow(
                        plan_id=plan,
                        environment="",
                        baseline_id=f"{plan}r0",
                        budgets_json=json.dumps({"max_p95_ms": 500.0}),
                        approved_at=datetime.now(timezone.utc).replace(tzinfo=None),
                    )
                )
        s.commit()


# ---------- F-2 / F-3: list routes make the same number of queries at any size ----------


def test_project_list_makes_a_fixed_number_of_queries():
    client = TestClient(app)
    _seed(1, prefix="a")
    small = client.get("/api/projects")
    _seed(20, prefix="b")
    large = client.get("/api/projects")
    assert large.status_code == 200 and len(large.json()["projects"]) == 21
    assert _queries(large) == _queries(small) <= 4


def test_project_list_still_reports_tests_and_last_run():
    _seed(2, prefix="c")
    with get_session() as s:
        s.add(ProjectRow(id="empty", name="Empty", settings_json="{}"))
        s.commit()
    projects = {p["project_id"]: p for p in TestClient(app).get("/api/projects").json()["projects"]}
    assert projects["cp1"]["tests"] == 2
    # The newer of the project's two runs, with its verdict.
    assert projects["cp1"]["last_run"] == {"verdict": "pass", "at": "2026-01-01T00:11:00"}
    assert projects["empty"]["tests"] == 0 and projects["empty"]["last_run"] is None


def test_plan_list_makes_a_fixed_number_of_queries():
    client = TestClient(app)
    _seed(1, prefix="d")
    small = client.get("/api/plans")
    _seed(20, prefix="e")
    large = client.get("/api/plans")
    assert large.status_code == 200 and len(large.json()["plans"]) == 42
    assert _queries(large) == _queries(small) <= 8


def test_plan_list_still_reports_script_counts_and_release_status():
    _seed(1, prefix="f")
    plans = {p["plan_id"]: p for p in TestClient(app).get("/api/plans?project_id=fp0").json()["plans"]}
    assert plans["fp0t0"]["script_count"] == 2 and plans["fp0t1"]["script_count"] == 0
    latest = plans["fp0t0"]["latest_report"]
    assert latest["run_id"] == "fp0t0r1" and latest["verdict"] == "pass"
    # The run has no p95, so the budget cannot be judged; what matters is that it was evaluated.
    assert latest["release_status"] is not None
    assert plans["fp0t1"]["latest_report"] is None


# ---------- F-1: compressed responses ----------


def _built_asset(suffix: str) -> Path:
    assets = sorted((_SPA_DIR / "assets").glob(f"*{suffix}"), key=lambda p: p.stat().st_size)
    if not assets:
        pytest.skip("no frontend build in this checkout")
    return assets[-1]


def test_javascript_assets_are_gzipped_when_the_browser_asks():
    asset = _built_asset(".js")
    client = TestClient(app)
    response = client.get(f"/assets/{asset.name}", headers={"Accept-Encoding": "gzip, br"})
    assert response.status_code == 200
    assert response.headers["content-encoding"] == "gzip"
    assert "accept-encoding" in response.headers["vary"].lower()
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert response.content == asset.read_bytes()  # httpx decodes it again
    raw = client.get(f"/assets/{asset.name}", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in raw.headers and raw.content == asset.read_bytes()


def test_json_responses_are_gzipped_and_keep_their_headers():
    _seed(3, prefix="g")
    client = TestClient(app)
    with client.stream("GET", "/api/plans", headers={"Accept-Encoding": "gzip"}) as response:
        wire = b"".join(response.iter_raw())
    assert response.headers["content-encoding"] == "gzip"
    assert json.loads(gzip.decompress(wire))["plans"]
    assert len(wire) < len(gzip.decompress(wire))
    # The security and timing middlewares still apply.
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "server-timing" in response.headers


def test_small_and_already_compressed_responses_are_left_alone():
    client = TestClient(app)
    small = client.get("/api/workspace/session", headers={"Accept-Encoding": "gzip"})
    assert "content-encoding" not in small.headers
    assert app_module._COMPRESSION_EXCLUDED >= {
        "application/zip",
        "application/pdf",
        "text/event-stream",
        "image/png",
    }


def test_html_keeps_its_content_security_policy_when_compressed():
    if not (_SPA_DIR / "index.html").is_file():
        pytest.skip("no frontend build in this checkout")
    response = TestClient(app).get("/legacy", headers={"Accept-Encoding": "gzip"})
    assert response.headers["content-encoding"] == "gzip"
    assert "default-src 'self'" in response.headers["content-security-policy"]


# ---------- F-6: the schema head is read once per process ----------


def test_health_reads_the_migration_scripts_once(monkeypatch):
    from alembic.script import ScriptDirectory

    from perfagent.db import migrate

    client = TestClient(app)
    client.get("/api/health")  # opens (and migrates) the test database first
    migrate.head_revision.cache_clear()
    calls = []
    original = ScriptDirectory.from_config
    monkeypatch.setattr(ScriptDirectory, "from_config", lambda cfg: calls.append(1) or original(cfg))
    for _ in range(3):
        response = client.get("/api/health")
        assert response.json()["database"]["schema_up_to_date"] is True
    assert len(calls) == 1
    assert _queries(response) <= 3  # SELECT 1 and reading the revision, on one connection


# ---------- F-7: uploads are parsed off the event loop ----------


def _loop_running() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def test_data_uploads_are_parsed_off_the_event_loop(monkeypatch):
    seen = []
    original = app_module.load_data
    monkeypatch.setattr(app_module, "load_data", lambda *a: seen.append(_loop_running()) or original(*a))
    response = TestClient(app).post("/api/data", files={"file": ("users.csv", b"user,pass\na,b\n", "text/csv")})
    assert response.status_code == 200 and response.json()["row_count"] == 1
    assert seen == [False]


def test_data_file_refresh_is_parsed_off_the_event_loop(monkeypatch):
    from perfagent.api import test_data

    seen = []
    original = test_data.load_data
    monkeypatch.setattr(test_data, "load_data", lambda *a: seen.append(_loop_running()) or original(*a))
    # The route answers 404 for an unknown project before parsing; reaching the worker thread is the point.
    TestClient(app).post("/api/projects/nope/data-files/nope", files={"file": ("u.csv", b"a\n1\n", "text/csv")})
    with get_session() as s:
        s.add(ProjectRow(id="refresh", name="Refresh", settings_json="{}"))
        s.commit()
    upload = TestClient(app).post("/api/data", files={"file": ("u.csv", b"a\n1\n", "text/csv")}).json()
    with get_session() as s:
        s.add(
            PlanRow(
                id="refresh-plan",
                project_id="refresh",
                target_base_url="https://shop.test",
                goal="g",
                load_model_json=json.dumps({"data_file": {"data_file_id": upload["data_file_id"]}}),
            )
        )
        s.commit()
    seen.clear()
    response = TestClient(app).post(
        f"/api/projects/refresh/data-files/{upload['data_file_id']}",
        files={"file": ("u.csv", b"a\n1\n2\n", "text/csv")},
    )
    assert response.status_code == 200, response.text
    assert seen == [False]


# ---------- the chat checkpoint file follows the SQLite database ----------


@pytest.mark.parametrize(
    ("database_url", "expected"),
    [
        ("sqlite:///perfagent.db", "perfagent_chat.db"),  # the default: unchanged for existing users
        ("sqlite:////srv/data/qa.db", "/srv/data/qa_chat.db"),
        ("sqlite:///scratch/work.sqlite", "scratch/work_chat.sqlite"),
        ("sqlite:///:memory:", ":memory:"),
        ("sqlite://", ":memory:"),
        ("", "perfagent_chat.db"),
    ],
)
def test_chat_checkpoints_sit_beside_the_sqlite_database(database_url, expected):
    from perfagent.chat.service import chat_checkpoint_path

    assert chat_checkpoint_path("", database_url) == expected


def test_an_explicit_chat_checkpoint_setting_wins():
    from perfagent.chat.service import chat_checkpoint_path

    assert chat_checkpoint_path("/tmp/chats.db", "sqlite:////srv/qa.db") == "/tmp/chats.db"
    assert chat_checkpoint_path(" :memory: ", "sqlite:////srv/qa.db") == ":memory:"
    assert chat_checkpoint_path("", "postgresql://u@h/db") == ""


def test_the_checkpointer_opens_the_file_beside_the_database(tmp_path):
    from perfagent.chat.service import make_checkpointer

    _, close = make_checkpointer("", f"sqlite:///{tmp_path}/scratch.db")
    close()
    assert (tmp_path / "scratch_chat.db").is_file()

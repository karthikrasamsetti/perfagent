"""Test configuration.

By default every test uses its own throw-away SQLite file — nothing to set up.

To run the WHOLE suite against a real Postgres instead (to prove the app behaves the
same there), point this variable at an empty database you can create schemas in:

    PERFAGENT_TEST_DATABASE_URL=postgresql://user:password@localhost:5432/perfagent_test
    uv run pytest -q -n auto

Each test's database then becomes its own schema in that Postgres database (dropped
again at the end), so tests stay isolated and can still run in parallel.
"""

from __future__ import annotations

import os
import tempfile
import uuid

import sqlalchemy

# Starlette's test client sends "Host: testserver"; the local app accepts only
# loopback names and names listed here.
os.environ.setdefault("PERFAGENT_ALLOWED_HOSTS", '["testserver"]')
# Many tests call the same routes within a minute; rate limits get their own tests.
os.environ.setdefault("PERFAGENT_RATE_LIMITS_ENABLED", "false")
# Second safety net: even code that reaches the real get_engine (say, through an import
# taken before the fixture below patched it) gets a throw-away file, never the .env database.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp(prefix='perfagent-tests-')}/not-the-env-database.db"

_PG_URL = os.environ.get("PERFAGENT_TEST_DATABASE_URL", "").strip()
_schemas: list[str] = []
_schema_for: dict[str, str] = {}

if _PG_URL:
    from sqlalchemy.pool import NullPool

    from perfagent.db.connection import normalise_url

    _real_create_engine = sqlalchemy.create_engine
    _pg = normalise_url(_PG_URL)

    def _create_engine(url, *args, **kwargs):
        """sqlite:///… in a test  ->  a fresh schema in the Postgres test database."""
        if not str(url).startswith("sqlite"):
            return _real_create_engine(url, *args, **kwargs)
        # The same SQLite path always maps to the same schema, exactly as the same
        # path is the same file: some fixtures open their database more than once.
        schema = _schema_for.get(str(url))
        if schema is None:
            schema = _schema_for[str(url)] = "t_" + uuid.uuid4().hex[:16]
            admin = _real_create_engine(_pg, poolclass=NullPool)
            with admin.begin() as conn:
                conn.execute(sqlalchemy.text(f'CREATE SCHEMA "{schema}"'))
            admin.dispose()
            _schemas.append(schema)
        return _real_create_engine(
            _pg,
            poolclass=NullPool,
            connect_args={"options": f"-c timezone=utc -c search_path={schema}"},
        )

    # Patched before any test module (or the app) imports create_engine.
    sqlalchemy.create_engine = _create_engine

    def pytest_sessionfinish(session, exitstatus):
        admin = _real_create_engine(_pg, poolclass=NullPool)
        try:
            with admin.connect() as conn:
                for schema in _schemas:
                    # Release each schema's locks before cleaning up the next one.
                    with conn.begin():
                        conn.execute(sqlalchemy.text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        finally:
            admin.dispose()


def pytest_report_header(config):
    if _PG_URL:
        from perfagent.db.connection import safe_url

        return f"perfagent database under test: {safe_url(_PG_URL)} (one schema per test)"
    return "perfagent database under test: SQLite (one temp file per test)"


import pytest as _pytest  # noqa: E402  (kept beside the fixtures it serves)


@_pytest.fixture(autouse=True)
def _never_touch_the_configured_database(request, tmp_path_factory, monkeypatch):
    """Safety net: a test that does not set up its own database gets a throw-away one.

    Tests must never read or write the database configured in .env. Fixtures that patch
    get_engine themselves (most API tests) run after this one and take precedence.
    """
    if request.node.get_closest_marker("real_engine"):
        yield  # the test exercises get_engine itself and points it somewhere safe
        return
    import threading

    from perfagent.db import models as dbmodels

    original = dbmodels.get_engine
    holder: dict = {}
    lock = threading.Lock()

    def isolated_engine(db_url=None):
        if db_url:
            return original(db_url)
        with lock:
            return _create()

    def _create():
        if "engine" not in holder:
            from perfagent.db.connection import build_engine
            from perfagent.db.migrate import prepare_database

            path = tmp_path_factory.mktemp("isolated-db") / "test.db"
            holder["engine"] = build_engine(f"sqlite:///{path}")
            prepare_database(holder["engine"])
        return holder["engine"]

    monkeypatch.setattr(dbmodels, "_engine", None)
    monkeypatch.setattr(dbmodels, "get_engine", isolated_engine)
    yield
    if "engine" in holder:
        holder["engine"].dispose()


# Hosted (managed) workspace behind a simulated sign-in gateway, shared by the
# organization tests: hosted(method, path, who, org=None, email=None, **kwargs).
# email is the verified address the gateway sends (X-PerfAgent-Email).
GATEWAY_SECRET = "gateway-" * 5


@_pytest.fixture
def hosted(monkeypatch):
    from fastapi.testclient import TestClient
    from pydantic import SecretStr

    from perfagent import config
    from perfagent.api import access
    from perfagent.config import Settings

    settings = Settings(
        _env_file=None,
        perfagent_access_mode="managed",
        perfagent_gateway_secret=SecretStr(GATEWAY_SECRET),
        perfagent_workspace_members={"founder"},
    )
    monkeypatch.setattr(access, "get_settings", lambda: settings)
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    from perfagent.api.app import app

    with TestClient(app) as client:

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

        yield call

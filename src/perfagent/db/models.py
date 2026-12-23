"""Database — persists plans, scripts, and uploaded data files, with lineage.

SQLite by default (a file on disk) so there's nothing to install; Postgres when
DATABASE_URL points at one (see db/connection.py). The models below are the same
for both. Schema changes go through Alembic migrations (db/migrate.py).

Each script row points back to
the plan row it came from; a data-file row is standalone (uploaded once, referenced
by filename in the plan's LoadModel) so lineage is queryable.
"""

from __future__ import annotations

import enum
import threading
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    with_loader_criteria,
)

from perfagent.db.connection import build_engine, install_sanitiser, safe_url
from perfagent.tenancy import LOCAL_ORG_ID, OrganizationRequired, current_org_id, scoping_disabled


def _new_id() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class OrganizationRow(Base):
    """A customer organization. Every tenant row below belongs to exactly one."""

    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(default=_now)
    limits_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}")
    deletion_after: Mapped[datetime | None] = mapped_column(nullable=True)


class UserRow(Base):
    """A person, identified by the stable subject the sign-in gateway asserts."""

    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    subject: Mapped[str] = mapped_column(String(255), unique=True)
    email: Mapped[str] = mapped_column(String(255), default="")
    name: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)


class MembershipRow(Base):
    """A user's role in one organization: owner, admin, member or viewer."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("org_id", "user_id", name="uq_memberships_org_user"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(default=_now)
    notifications_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class InvitationRow(Base):
    """An invitation to join an organization. Only a hash of its one-time token is stored."""

    __tablename__ = "invitations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    org_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)
    expires_at: Mapped[datetime]
    accepted_at: Mapped[datetime | None] = mapped_column(nullable=True)


class TenantMixin:
    """Customer data: filtered to the current organization and stamped with it on insert.

    See perfagent/tenancy.py. ``org_id`` is set from the current organization when a row
    is created; reads, updates and deletes only ever see the current organization's rows.
    """

    org_id: Mapped[str] = mapped_column(String(32), index=True, server_default=LOCAL_ORG_ID)


class ApprovedTargetRow(TenantMixin, Base):
    """A site the organization has proven it controls, so hosted runs may send load to it."""

    __tablename__ = "approved_targets"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    origin: Mapped[str] = mapped_column(String(300), index=True)
    token: Mapped[str] = mapped_column(String(64))
    created_by: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)
    verified_at: Mapped[datetime | None] = mapped_column(nullable=True)


class ProjectRow(TenantMixin, Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    settings_json: Mapped[str] = mapped_column(Text, default="{}")


class ShareLinkRow(TenantMixin, Base):
    """A read-only link to a client page (F7). Only the token's sha256 is stored, never the token.

    The page is rendered once when the link is made and kept in ``html``; revoking or expiry
    clears it, and the row itself is kept a while for the list and the activity log.
    """

    __tablename__ = "share_links"
    __table_args__ = (Index("ix_share_links_org_project", "org_id", "project_id"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_id: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(20))  # run | releases
    run_id: Mapped[str] = mapped_column(String(64), default="")
    environment: Mapped[str] = mapped_column(String(100), default="")
    client_name: Mapped[str] = mapped_column(String(80), default="")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    html: Mapped[str] = mapped_column(Text, default="")
    render_version: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)
    expires_at: Mapped[datetime] = mapped_column()
    revoked_at: Mapped[datetime | None] = mapped_column(nullable=True)
    view_count: Mapped[int] = mapped_column(default=0)
    last_opened_at: Mapped[datetime | None] = mapped_column(nullable=True)
    last_audited_at: Mapped[datetime | None] = mapped_column(nullable=True)


class ProjectEnvironmentRow(TenantMixin, Base):
    """A place a project's tests run against (F8): its site, sign-in origins and load limits.

    Names are unique in a project ignoring case (``name_lower``). No foreign key to projects,
    like share links: project delete removes the rows itself.
    """

    __tablename__ = "project_environments"
    __table_args__ = (
        UniqueConstraint("org_id", "project_id", "name_lower", name="uq_project_environments_org_project_name"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_id: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(40))
    name_lower: Mapped[str] = mapped_column(String(40))
    target_base_url: Mapped[str] = mapped_column(String(500))
    # Sign-in and identity-provider origins the environment's secrets may also be sent to (at most 5).
    extra_origins_json: Mapped[str] = mapped_column(Text, default="[]")
    data_file_id: Mapped[str] = mapped_column(String(32), default="")
    max_users: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_rps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    production: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)
    updated_at: Mapped[datetime] = mapped_column(default=_now, onupdate=_now)


class ProjectSecretRow(TenantMixin, Base):
    """One encrypted secret value (F8). See perfagent/secret_store.

    ``environment_id`` is "" for a secret every environment of the project shares ("" rather
    than NULL, so the unique constraint holds). Only ``purpose`` "request" is ever given to a
    run. The value is never stored in the clear and never returned; there is no hint column.
    """

    __tablename__ = "project_secrets"
    __table_args__ = (
        UniqueConstraint(
            "org_id", "project_id", "environment_id", "purpose", "name", name="uq_project_secrets_scope_name"
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_id: Mapped[str] = mapped_column(String(32), index=True)
    environment_id: Mapped[str] = mapped_column(String(32), default="")
    name: Mapped[str] = mapped_column(String(40))
    purpose: Mapped[str] = mapped_column(String(10), default="request")
    ciphertext: Mapped[str] = mapped_column(Text)
    key_id: Mapped[str] = mapped_column(String(8))
    version: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[str] = mapped_column(String(255), default="")
    updated_by: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)
    updated_at: Mapped[datetime] = mapped_column(default=_now, onupdate=_now)


class ExternalRunRow(TenantMixin, Base):
    __tablename__ = "external_runs"
    __table_args__ = (Index("ix_external_runs_org_finished", "org_id", "finished_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(default=_now)
    configuration: Mapped[dict] = mapped_column(JSON)
    release: Mapped[str] = mapped_column(String(100))
    latest_telemetry: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    provider_run: Mapped[str | None] = mapped_column(String(32))
    phase: Mapped[str] = mapped_column(String(32), default="dispatching")
    conclusion: Mapped[str | None] = mapped_column(String(32))
    report_id: Mapped[str | None] = mapped_column(String(32))
    detail: Mapped[str] = mapped_column(Text, default="")
    failures: Mapped[int] = mapped_column(Integer, default=0)
    next_check: Mapped[float | None] = mapped_column(Float, index=True)
    # First observed provider execution and last recorded state change (not every poll).
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Commit the provider actually tested, when known; compared with the reviewed commit.
    run_commit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Set once, when the provider's conclusion is first stored; import retries do not move it.
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CiPublisherRow(TenantMixin, Base):
    __tablename__ = "ci_publishers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    configuration_json: Mapped[str] = mapped_column(Text)
    last_run_id: Mapped[str | None] = mapped_column(String(32), nullable=True)


class WorkspaceDraftRow(TenantMixin, Base):
    __tablename__ = "workspace_drafts"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    draft_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    payload_json: Mapped[str] = mapped_column(Text)


class WorkloadRow(TenantMixin, Base):
    __tablename__ = "test_workloads"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    plan_id: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(120))
    profile_json: Mapped[str] = mapped_column(Text)
    thresholds_json: Mapped[str] = mapped_column(Text, default="[]")


class PlanRow(TenantMixin, Base):
    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    source_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    target_base_url: Mapped[str] = mapped_column(String(500))
    goal: Mapped[str] = mapped_column(Text, default="")
    # The full LoadModel stored as JSON text (model_dump_json).
    load_model_json: Mapped[str] = mapped_column(Text)
    review_sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The plan exactly as the AI drafted it (after deterministic controls), so Review can
    # show "Changes from the AI draft". Empty for plans drafted without AI.
    ai_draft_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    scripts: Mapped[list[ScriptRow]] = relationship(back_populates="plan", cascade="all, delete-orphan")


class ScriptRow(TenantMixin, Base):
    __tablename__ = "scripts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id"))
    tool: Mapped[str] = mapped_column(String(50))
    filename: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)

    plan: Mapped[PlanRow] = relationship(back_populates="scripts")


class DataFileRow(TenantMixin, Base):
    """An uploaded test-data file. Content is stored so the runner can write it
    next to the generated script at run time. Values never go to the LLM."""

    __tablename__ = "data_files"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    filename: Mapped[str] = mapped_column(String(255))
    source_format: Mapped[str] = mapped_column(String(20), default="csv")
    columns_csv: Mapped[str] = mapped_column(Text, default="")  # comma-joined field names
    row_count: Mapped[int] = mapped_column(default=0)
    content: Mapped[str] = mapped_column(Text)  # the raw file text
    # {"column": {"distinct": n, "repeats": m}} (F5); "" for files stored earlier.
    stats_json: Mapped[str] = mapped_column(Text, default="", server_default="")

    @property
    def columns(self) -> list[str]:
        return [c for c in self.columns_csv.split(",") if c]


class ScriptSnapshotRow(TenantMixin, Base):
    """Immutable execution inputs for a script version (never sent in reports)."""

    __tablename__ = "script_snapshots"
    script_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    load_model_json: Mapped[str] = mapped_column(Text, default="")
    data_filename: Mapped[str] = mapped_column(Text, default="")
    data_content: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")


class ScriptVerificationRow(TenantMixin, Base):
    """Outcome of a bounded check against a frozen k6 script version."""

    __tablename__ = "script_verifications"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    script_id: Mapped[str] = mapped_column(ForeignKey("script_snapshots.script_id", ondelete="CASCADE"), index=True)
    started_at: Mapped[float] = mapped_column(Float)
    completed_at: Mapped[float] = mapped_column(Float)
    all_ok: Mapped[bool]
    journeys_checked: Mapped[int]


class RunCheckpointRow(TenantMixin, Base):
    """Short-lived execution evidence until a terminal report is saved."""

    __tablename__ = "run_checkpoints"

    run_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    script_id: Mapped[str] = mapped_column(ForeignKey("scripts.id", ondelete="CASCADE"))
    updated_at: Mapped[float] = mapped_column(Float)
    payload_json: Mapped[str] = mapped_column(Text)


class RunResultRow(TenantMixin, Base):
    """A finished run's key metrics — stored so later runs can compare against it
    (baseline / regression). One row per completed run of a plan."""

    __tablename__ = "run_results"
    # Run lists, the dashboard and the release timeline read the newest runs first. Every
    # query also filters on org_id, so it leads both indexes; otherwise the database picks
    # the org_id index and sorts every run.
    __table_args__ = (
        Index("ix_run_results_org_created", "org_id", "created_at"),
        Index("ix_run_results_org_plan_created", "org_id", "plan_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    plan_id: Mapped[str] = mapped_column(String(32), index=True)
    target_base_url: Mapped[str] = mapped_column(String(500), default="")
    verdict: Mapped[str] = mapped_column(String(20), default="")  # pass/fail/inconclusive/none
    requests: Mapped[int] = mapped_column(default=0)
    error_rate: Mapped[float] = mapped_column(Float, default=0.0)
    rps: Mapped[float] = mapped_column(Float, default=0.0)
    p95_ms: Mapped[float] = mapped_column(Float, default=0.0)
    p99_ms: Mapped[float] = mapped_column(Float, default=0.0)
    avg_ms: Mapped[float] = mapped_column(Float, default=0.0)
    goal: Mapped[str] = mapped_column(Text, default="")  # plan goal, for the history list
    report_json: Mapped[str] = mapped_column(Text, default="")  # full saved report (verdict, diagnosis, narrative...)
    # Kept in step with report_json on every save (see _summarise_run below), so lists can
    # filter runs without reading each report.
    run_status: Mapped[str] = mapped_column(String(20), default="finished", server_default="finished")
    run_mode: Mapped[str] = mapped_column(String(20), default="full", server_default="full")
    is_sample: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    release_label: Mapped[str] = mapped_column(String(120), default="", server_default="")
    environment: Mapped[str] = mapped_column(String(120), default="", server_default="")


class ReleasePolicyRow(TenantMixin, Base):
    """An approved reference and its budgets for one test environment."""

    __tablename__ = "release_policies"

    plan_id: Mapped[str] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), primary_key=True)
    environment: Mapped[str] = mapped_column(Text, primary_key=True)
    baseline_id: Mapped[str] = mapped_column(ForeignKey("run_results.id", ondelete="CASCADE"))
    budgets_json: Mapped[str] = mapped_column(Text)
    approved_at: Mapped[datetime]


class AuditRow(TenantMixin, Base):
    """A durable record of a consequential action — who/what/when, for the activity log.

    This is the audit trail: plan created/approved, script generated, run started (with
    target + user count — the action with real consequences), run finished, downloads.
    Never stores secrets or raw bodies — ids, targets, counts and a short summary only.
    """

    __tablename__ = "audit"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    created_at: Mapped[datetime] = mapped_column(default=_now, index=True)
    action: Mapped[str] = mapped_column(String(40), index=True)  # e.g. run.started
    entity: Mapped[str] = mapped_column(String(20), default="")  # plan|script|run|data
    entity_id: Mapped[str] = mapped_column(String(32), default="")
    target: Mapped[str] = mapped_column(String(500), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[str] = mapped_column(String(80), default="local")  # future: real user
    tokens: Mapped[int] = mapped_column(default=0)  # LLM tokens for this action
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)  # rough cost estimate


class SlaProfileRow(TenantMixin, Base):
    """A reusable named set of thresholds (an SLA), applicable to any plan."""

    __tablename__ = "sla_profiles"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    name: Mapped[str] = mapped_column(String(120))
    thresholds_json: Mapped[str] = mapped_column(Text, default="[]")


class TraceRow(TenantMixin, Base):
    """A trace of a single LLM call — for debugging the AI steps.

    Records which step called the model, the model, token usage, latency, and whether
    it succeeded, so you can see 'the dynamize call took 3.2s / 1,400 tokens / ok'.
    """

    __tablename__ = "traces"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    created_at: Mapped[datetime] = mapped_column(default=_now, index=True)
    step: Mapped[str] = mapped_column(String(40), default="")  # plan | chat | dynamize | narrate
    job: Mapped[str] = mapped_column(String(20), default="")  # planning | describe | reports | review
    provider: Mapped[str] = mapped_column(String(30), default="")
    model: Mapped[str] = mapped_column(String(80), default="")
    prompt_tokens: Mapped[int] = mapped_column(default=0)
    completion_tokens: Mapped[int] = mapped_column(default=0)
    # From the price table; None when the model's price is unknown.
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    # What the call was for, when known.
    project_id: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None, index=True)
    plan_id: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None, index=True)
    run_id: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None, index=True)
    # A reply served from the AI reply cache: what the original call cost.
    saved_usd: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    latency_ms: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(20), default="ok")  # ok | cached | error | blocked
    redactions: Mapped[int] = mapped_column(default=0)
    # What the guardrails did: values hidden by kind, text flagged as instructions,
    # hosts removed from the reply and why a call was refused (JSON, empty when nothing).
    guard_json: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str] = mapped_column(Text, default="")


class AICacheRow(TenantMixin, Base):
    """A stored AI reply, reused for the same redacted request until it expires.

    ``key`` hashes the organization, models, reply schema and the redacted prompts, so a
    reply is only ever served to the organization that paid for it. The reply is stored as
    the model returned it, before identifiers are restored, so no restored value is kept.
    """

    __tablename__ = "ai_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    expires_at: Mapped[datetime] = mapped_column(index=True)
    step: Mapped[str] = mapped_column(String(40), default="")
    provider: Mapped[str] = mapped_column(String(30), default="")
    model: Mapped[str] = mapped_column(String(80), default="")
    reply_json: Mapped[str] = mapped_column(Text)
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    hits: Mapped[int] = mapped_column(default=0)


class IntegrationSettingsRow(TenantMixin, Base):
    """Saved, NON-secret Git and Jenkins details, so users don't retype them.

    One row per plan (plan_id = the plan's id) plus one row with plan_id "__last__"
    holding the most recently used values, used as defaults for new plans.
    Tokens, API keys and test secrets are never stored here (see perfagent.integrations).
    Its own table, so existing databases just gain it on start-up — no migration.
    """

    __tablename__ = "integration_settings"
    __table_args__ = (UniqueConstraint("org_id", "plan_id", name="uq_integration_settings_org_plan"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    plan_id: Mapped[str] = mapped_column(String(32), index=True)
    updated_at: Mapped[datetime] = mapped_column(default=_now, onupdate=_now)
    git_json: Mapped[str] = mapped_column(Text, default="{}")  # repo, branch, framework, ...
    jenkins_json: Mapped[str] = mapped_column(Text, default="{}")  # url, user name, job, ...


class ChatSessionRow(TenantMixin, Base):
    """One planning conversation — the index row for the Conversation mode.

    The conversation itself (messages, the structured draft, the last plan) lives in
    the LangGraph checkpoint store, keyed by this row's id (the thread id). This row
    only holds what the "recent conversations" list needs. Message text is stored
    with one-way secrets already masked. Its own table, so existing databases just
    gain it on start-up — no migration.
    """

    __tablename__ = "chat_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_new_id)
    project_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    test_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now)
    updated_at: Mapped[datetime] = mapped_column(default=_now, onupdate=_now, index=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    # collecting | ready | planned
    status: Mapped[str] = mapped_column(String(20), default="collecting")
    turns: Mapped[int] = mapped_column(default=0)  # user turns so far
    plan_id: Mapped[str] = mapped_column(String(32), default="")  # last plan built from it


install_sanitiser(Base)


# ---- Organization scoping (perfagent/tenancy.py) --------------------------------------
# Registered on the Session class, so every session (the app's and tests') is scoped.


@event.listens_for(Session, "do_orm_execute")
def _scope_to_organization(state) -> None:
    """Add "org_id = current organization" to every ORM select, update and delete."""
    if scoping_disabled() or not (state.is_select or state.is_update or state.is_delete):
        return
    if state.is_column_load or state.is_relationship_load:
        return  # the parent query was already scoped
    org = current_org_id()
    state.statement = state.statement.options(
        with_loader_criteria(TenantMixin, lambda cls: cls.org_id == org, include_aliases=True)
    )


@event.listens_for(Session, "after_begin")
def _tell_postgres_the_organization(session, _transaction, connection) -> None:
    """PostgreSQL row-level security (migration 0017) reads the organization per transaction.

    With no organization (hosted request before one is chosen) nothing matches, so the
    database returns no customer rows instead of everyone's.
    """
    if connection.dialect.name != "postgresql":
        return
    bypass = scoping_disabled()
    try:
        org = "" if bypass else current_org_id()
    except OrganizationRequired:
        org = ""
    connection.execute(
        text("SELECT set_config('perfagent.org_id', :org, true), set_config('perfagent.org_bypass', :bypass, true)"),
        {"org": org, "bypass": "on" if bypass else "off"},
    )


@event.listens_for(Session, "before_flush")
def _stamp_organization(session, _context, _instances) -> None:
    """New rows belong to the current organization; rows of another one are never written."""
    if scoping_disabled():
        return
    org = None
    for obj in list(session.new) + list(session.dirty) + list(session.deleted):
        if not isinstance(obj, TenantMixin):
            continue
        org = org or current_org_id()
        if obj in session.new and not obj.org_id:
            obj.org_id = org
        elif obj.org_id != org:
            raise PermissionError("This record belongs to another organization.")


_engine = None
_engine_lock = threading.Lock()


def get_engine(db_url: str | None = None):
    """The app's database engine, created on first use.

    The URL comes from the DATABASE_URL setting (SQLite file by default, Postgres
    when set). On first use the schema is brought up to date — see db/migrate.py.
    """
    global _engine
    if _engine is None:
        # The page fires several API calls at once on load; the lock makes sure only
        # one of them sets the database up.
        with _engine_lock:
            if _engine is None:
                from perfagent.config import get_settings
                from perfagent.db.migrate import prepare_database
                from perfagent.logging_config import get_logger

                settings = get_settings()
                url = db_url or settings.database_url
                engine = build_engine(url, pool_size=settings.database_pool_size)
                try:
                    prepare_database(engine)
                except Exception as e:
                    engine.dispose()
                    get_logger("perfagent.db").error(
                        "db.unavailable", database=safe_url(url), error=f"{type(e).__name__}: {e}"[:400]
                    )
                    raise RuntimeError(
                        f"Could not open the database at {safe_url(url)}. Check "
                        f"DATABASE_URL and that the database is running and reachable. "
                        f"({type(e).__name__})"
                    ) from e
                get_logger("perfagent.db").info(
                    "db.ready", backend=engine.url.get_backend_name(), database=safe_url(url)
                )
                _engine = engine
    return _engine


def get_session() -> Session:
    return Session(get_engine())


class RunStatus(str, enum.Enum):
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    INCONCLUSIVE = "inconclusive"


class RunRecord(TenantMixin, Base):
    __tablename__ = "run_records"

    run_id = Column(String, primary_key=True)
    scenario = Column(String, nullable=False, index=True)
    environment = Column(String, nullable=False, index=True)
    target_url = Column(String, nullable=False)
    load_tool = Column(String, nullable=False, default="k6")
    status = Column(SAEnum(RunStatus), nullable=False, index=True)

    started_at = Column(DateTime(timezone=True), nullable=False, index=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    total_requests = Column(Integer, default=0)
    error_rate = Column(Float, default=0.0)
    p50_ms = Column(Float, nullable=True)
    p90_ms = Column(Float, nullable=True)
    p95_ms = Column(Float, nullable=True)
    p99_ms = Column(Float, nullable=True)
    rps = Column(Float, nullable=True)
    max_vus = Column(Integer, nullable=True)

    verdict = Column(String, nullable=True)
    thresholds = Column(JSON, nullable=True)
    coverage = Column(JSON, nullable=True)
    ai_narrative = Column(Text, nullable=True)
    requested_by = Column(String, nullable=True)

    def as_full_dict(self) -> dict:
        out = {}
        for c in self.__table__.columns:
            v = getattr(self, c.name)
            if isinstance(v, datetime):
                v = v.isoformat()
            elif isinstance(v, RunStatus):
                v = v.value
            out[c.name] = v
        return out


def run_summary(report_json: str) -> dict:
    """The summary columns of a saved run, read from its report."""
    from perfagent import fastjson

    try:
        report = fastjson.loads(report_json or "{}")
    except (ValueError, TypeError):
        report = {}
    if not isinstance(report, dict):
        report = {}
    execution = report.get("execution") or {}
    return {
        "run_status": str(report.get("status") or "finished")[:20],
        "run_mode": str(execution.get("mode") or "full")[:20],
        "is_sample": bool(execution.get("sample")),
        "release_label": str(execution.get("release_label") or "").strip()[:120],
        "environment": str(execution.get("environment") or "").strip()[:120],
    }


@event.listens_for(RunResultRow, "before_insert")
@event.listens_for(RunResultRow, "before_update")
def _summarise_run(_mapper, _connection, target: RunResultRow) -> None:
    from sqlalchemy import inspect as sa_inspect

    state = sa_inspect(target)
    if state.persistent and not state.attrs.report_json.history.has_changes():
        return
    for key, value in run_summary(target.report_json).items():
        setattr(target, key, value)

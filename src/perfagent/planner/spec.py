"""Planner input types: what the user supplies to get a plan drafted."""

from __future__ import annotations

import re
from math import isfinite
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from perfagent.contracts.load_model import (
    Assertion,
    ExecutorOptions,
    Extract,
    FilePart,
    HttpMethod,
    LoadProfile,
    LoadProfileType,
    Scenario,
    Stage,
    ThinkTime,
    Threshold,
)


class DetectedCorrelation(BaseModel):
    """A value this endpoint sends that came from an earlier response.

    Found by an importer (a HAR response value reused in a later request, or a Postman
    test script that saves a response field). The endpoint's path/body already carry
    ``${var}``; the planner adds the matching capture on the earlier request.
    """

    var: str = Field(..., pattern=r"^[A-Za-z_][A-Za-z0-9_]*$", max_length=64)
    from_method: HttpMethod
    from_path: str
    source: Literal["json", "header"] = "json"
    source_path: str = Field(
        ..., min_length=1, max_length=200, description="JSON field (dotted) or header name in the earlier response."
    )
    used_in: Literal["path", "body", "header"] = "path"
    field: str = Field(default="", max_length=200, description="Body field or header name the value is sent in.")
    header_value: str | None = Field(
        default=None, max_length=500, description="Header value with the placeholder, e.g. 'Bearer ${token}'."
    )


class EndpointSpec(BaseModel):
    """One endpoint the user wants covered.

    The evidence fields (expected_statuses onwards) are optional and come from an
    import: they let the planner add real checks, captures and weights instead of
    guessing. Plans drafted without them behave exactly as before.
    """

    method: HttpMethod = HttpMethod.GET
    path: str
    description: str | None = None
    example_body: dict | None = None
    assertions: list[Assertion] | None = None

    headers: dict[str, str] = Field(default_factory=dict)
    query_params: dict[str, str] = Field(default_factory=dict)
    # How the body is sent, as imported (cURL or JMeter). Left out, the plan sends JSON.
    body_format: Literal["json", "form", "multipart", "raw"] | None = None
    raw_body: str = Field(default="", max_length=200_000)
    content_type: str = Field(default="", max_length=200)
    files: list[FilePart] = Field(default_factory=list, max_length=10)
    extract: list[Extract] | None = Field(
        default=None,
        max_length=20,
        description="Values to capture from this response, as imported (e.g. a JMeter extractor).",
    )
    evidence_source: Literal["openapi", "postman", "har"] | None = None
    expected_statuses: list[int] | None = Field(default=None, max_length=20)
    response_fields: list[str] | None = Field(default=None, max_length=50)
    call_count: int | None = Field(default=None, ge=1, le=10_000_000)
    correlations: list[DetectedCorrelation] | None = Field(default=None, max_length=20)

    @model_validator(mode="before")
    @classmethod
    def merge_secret_headers(cls, data):
        """cURL and JMeter imports return sign-in headers apart, so screens can mask them.
        They are sent like any other header; a header typed by the user wins."""
        if isinstance(data, dict) and isinstance(data.get("secret_headers"), dict):
            data = dict(data)
            data["headers"] = {**data.pop("secret_headers"), **(data.get("headers") or {})}
            data.pop("secret_headers_shown", None)
        return data

    @field_validator("expected_statuses")
    @classmethod
    def statuses_are_http(cls, values: list[int] | None) -> list[int] | None:
        if values is not None and any(not 100 <= value <= 599 for value in values):
            raise ValueError("expected statuses must be HTTP status codes (100-599)")
        return values

    def success_status(self) -> int | None:
        """The single 2xx status this endpoint is expected to return, if evidence says so."""
        success = sorted({code for code in self.expected_statuses or [] if 200 <= code < 300})
        return success[0] if len(success) == 1 else None

    @field_validator("path")
    @classmethod
    def path_must_start_with_slash(cls, v: str) -> str:
        if not v.startswith("/"):
            raise ValueError(f"path must start with '/': got {v!r}")
        return path_params_as_values(v)


def path_params_as_values(path: str) -> str:
    """ "/carts/{cart_id}/items" -> "/carts/${cart_id}/items"; a bare {id} after /products
    becomes ${product_id}. API descriptions write path parameters as {name}; a plan sends a
    saved value, and k6 would otherwise send the braces literally."""
    from perfagent.explorer import _param_name

    return re.sub(r"(?<!\$)\{([A-Za-z_][A-Za-z0-9_]*)\}", lambda m: "${" + _param_name(path, m.group(1)) + "}", path)


class PlanRequest(BaseModel):
    """Everything the Planner needs to draft a LoadModel."""

    target_base_url: str
    endpoints: list[EndpointSpec] = Field(..., min_length=1)
    goal: str = ""
    project_id: str | None = None
    test_name: str = Field(default="", max_length=120)
    max_users: int = Field(default=100, gt=0)
    duration_seconds: int = Field(default=300, gt=0)
    profile_type: LoadProfileType = LoadProfileType.RAMP
    environment: str = ""
    insecure_tls: bool = False
    thresholds: list[Threshold] | None = None

    traffic_sample_rate: bool = Field(default=False, description="Request rate selected from a local aggregate sample.")
    target_request_rate: int | None = Field(default=None, ge=1, le=1_000_000)
    ramp_request_rate: bool = False
    test_intent: Literal["release", "peak", "breaking_point", "spike", "endurance", "rate_limit", "smoke"] | None = None
    success_criteria: list[str] = Field(
        default_factory=list,
        max_length=30,
        description="Business statements the test must prove, one per item, e.g. "
        "'checkout returns an order ID at 125 req/s'.",
    )
    target_iteration_rate: int | None = Field(default=None, ge=1, le=1_000_000)
    stages: list[Stage] | None = Field(default=None, min_length=1, max_length=20)
    think_time: ThinkTime | None = Field(
        default=None, description="Pause between steps for every journey, e.g. from the tester's notes (1 to 3 s)."
    )
    executor_options: ExecutorOptions | None = None
    explored_journey: Scenario | None = Field(
        default=None,
        description="A journey built by exploring the API (POST /api/explore). The plan keeps it "
        "exactly; the workload settings above still apply.",
    )
    explored_journeys: list[Scenario] | None = Field(
        default=None,
        min_length=1,
        max_length=12,
        description="Several weighted journeys, one per main transaction (POST /api/transactions). "
        "Kept exactly; a requests-per-second target is split across them by weight.",
    )
    data_file_id: str | None = Field(
        default=None, max_length=64, description="An uploaded data file (POST /api/data) the plan reads values from."
    )
    data_row_mode: str | None = Field(default=None, max_length=20)
    draft_id: str | None = Field(
        default=None,
        max_length=64,
        description="A saved test (plan_id) in the same project to update as a new revision instead of "
        "creating a new test. Earlier scripts and runs keep the revision they were made from.",
    )
    base_revision: str | None = Field(
        default=None,
        max_length=32,
        description="The revision the tester started from (the plan's load_model.guided_post_revision). "
        "Refused with 409 when the saved test has moved on since.",
    )

    @field_validator("success_criteria")
    @classmethod
    def bounded_criteria(cls, values: list[str]) -> list[str]:
        cleaned = [" ".join(value.split()) for value in values]
        if any(len(value) > 300 for value in cleaned):
            raise ValueError("Keep each success criterion under 300 characters.")
        return [value for value in cleaned if value]

    @model_validator(mode="after")
    def validate_workload(self) -> PlanRequest:
        if self.ramp_request_rate and (not self.target_request_rate or self.duration_seconds < 5):
            raise ValueError(
                "A requests-per-second test needs a target rate and at least 5 seconds. Change it under Traffic."
            )
        if self.target_iteration_rate is not None and self.target_request_rate is not None:
            raise ValueError("Choose requests per second or journey starts per second.")
        if self.executor_options:
            if (
                self.stages is not None
                or self.target_request_rate is not None
                or self.target_iteration_rate is not None
            ):
                raise ValueError("Choose one traffic schedule.")
            LoadProfile(
                stages=[Stage(duration_seconds=self.duration_seconds, target_users=self.max_users)],
                executor_options=self.executor_options,
            )
        if self.target_request_rate is not None or self.target_iteration_rate is not None:
            if self.stages is not None or self.profile_type != LoadProfileType.RAMP:
                raise ValueError("A constant rate target uses a duration instead of VU stages.")
        if self.stages is not None:
            if sum(stage.duration_seconds for stage in self.stages) != self.duration_seconds:
                raise ValueError("Stage durations must add up to the total duration.")
            if max(stage.target_users for stage in self.stages) != self.max_users:
                raise ValueError("The largest stage target must equal the requested peak users.")
        return self

    @field_validator("thresholds")
    @classmethod
    def known_thresholds(cls, values: list[Threshold] | None) -> list[Threshold] | None:
        for threshold in values or []:
            metric, value = threshold.metric, threshold.value
            if metric not in {
                "error_rate",
                "checks_rate",
                "p50_ms",
                "p90_ms",
                "p95_ms",
                "p99_ms",
                "avg_ms",
                "median_ms",
                "max_ms",
            } or not isfinite(value):
                raise ValueError("Choose a supported threshold metric and a finite limit.")
            if value < 0 or (metric in ("error_rate", "checks_rate") and value > 1):
                raise ValueError("Latency limits must be nonnegative and error rate must be between 0 and 1.")
        return values

    @field_validator("target_base_url")
    @classmethod
    def url_looks_valid(cls, v: str) -> str:
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("target_base_url must start with http:// or https://")
        return v.rstrip("/")


def endpoint_step_name(endpoint: EndpointSpec) -> str:
    """The step name a plan gives this endpoint: its description, or method and path."""
    if endpoint.description and endpoint.description.strip():
        return endpoint.description.strip()[:80]
    path = endpoint.path.split("?")[0].strip("/") or "home"
    return f"{endpoint.method.value} {path}"[:80]


_REPEAT_SUFFIX = re.compile(r" \(\d+\)$")


def step_endpoints(scenarios: list[Scenario], endpoints: list[EndpointSpec]) -> dict[int, EndpointSpec]:
    """Which supplied endpoint each step came from, keyed by ``id(step)``.

    Several requests can share a method and address (GraphQL sends every operation as
    POST /graphql). Looking them up by method and address alone gives every such step
    the last request's body. A step is matched by its name first; when the name does not
    tell, the n-th step on an address in a journey is the n-th request on that address.
    Steps whose address the user never supplied are left out.
    """
    groups: dict[tuple[str, str], list[EndpointSpec]] = {}
    for endpoint in endpoints:
        groups.setdefault((endpoint.method.value, endpoint.path), []).append(endpoint)
    out: dict[int, EndpointSpec] = {}
    for scenario in scenarios:
        used: dict[tuple[str, str], int] = {}
        for step in scenario.steps:
            key = (step.method.value, step.path)
            group = groups.get(key)
            if not group:
                continue
            base = _REPEAT_SUFFIX.sub("", step.name or "")
            named = [endpoint for endpoint in group if endpoint_step_name(endpoint) == base]
            position = used.get(key, 0)
            used[key] = position + 1
            out[id(step)] = named[0] if len(named) == 1 else group[min(position, len(group) - 1)]
    return out

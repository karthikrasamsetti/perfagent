"""Strict, bounded optional evidence embedded by the POSIX CI collector."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Number = Annotated[float, Field(ge=0, le=2**53, allow_inf_nan=False)]
Count = Annotated[int, Field(ge=0, le=2**53)]
Label = Annotated[str, Field(min_length=1, max_length=128)]


class EvidenceModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class SampleWindow(EvidenceModel):
    seconds: Number
    requests: Count
    p95: Number | None


class Sample(EvidenceModel):
    t: Number
    rps: Number
    p95: Number | None
    err: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)] | None
    active_vus: Count | None
    dropped_iterations: Count
    # Running totals and the latency window since the previous sample (newer collectors).
    requests: Count | None = None
    failed: Count | None = None
    throttled: Count | None = None
    window: SampleWindow | None = None

    @model_validator(mode="after")
    def valid_totals(self):
        if self.requests is not None and any(
            value is not None and value > self.requests for value in (self.failed, self.throttled)
        ):
            raise ValueError("Unexpected CI sample counts.")
        return self


class Endpoint(EvidenceModel):
    name: Label
    requests: Count
    failed: Count
    checks_failed: Count | None
    p95_ms: Number
    avg_ms: Number
    status_codes: dict[Annotated[str, Field(pattern=r"^(0|[1-5][0-9]{2})$")], Count] = Field(
        default_factory=dict, max_length=501
    )
    failure_example_ms: dict[Annotated[str, Field(pattern=r"^(0|[45][0-9]{2})$")], Number] = Field(
        default_factory=dict, max_length=8
    )
    retained: Annotated[int, Field(ge=1, le=2048)]

    @model_validator(mode="after")
    def valid_counts(self):
        if sum(self.status_codes.values()) > self.requests or any(
            not self.status_codes.get(code) for code in self.failure_example_ms
        ):
            raise ValueError("Unexpected CI status evidence.")
        if self.failed > self.requests or self.retained > self.requests:
            raise ValueError("Unexpected CI endpoint counts.")
        return self


class Check(EvidenceModel):
    name: Label
    passed: Count
    failed: Count
    total: Count

    @model_validator(mode="after")
    def valid_counts(self):
        if self.passed + self.failed != self.total:
            raise ValueError("Unexpected CI check counts.")
        return self


class ScopedFailure(EvidenceModel):
    endpoint: Label
    check: Label
    phase: Literal["", "Ramp up", "Steady state", "Ramp down", "Graceful stop"]
    count: Annotated[int, Field(ge=1, le=2**53)]


class ScopedCheck(EvidenceModel):
    endpoint: Label
    check: Label
    passed: Count
    failed: Count


BucketIndex = Annotated[str, Field(pattern=r"^([0-9]|[12][0-9])$")]
BucketCounts = Annotated[dict[BucketIndex, Count], Field(max_length=30)]


RegionName = Annotated[str, Field(pattern=r"^([a-z][a-z0-9-]{0,23}|unknown)$")]
Millis = Number | None


class RegionResult(EvidenceModel):
    """One region's share of a test loaded from several regions (F3), written by merge_k6."""

    name: RegionName
    parts: Annotated[int, Field(ge=0, le=20)]
    share: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    planned_share: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    requests: Count
    failed: Count
    error_rate: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
    rps: Number
    p50_ms: Millis
    p95_ms: Millis
    p99_ms: Millis
    avg_ms: Millis
    exact: bool
    missing_parts: Annotated[int, Field(ge=0, le=20)]

    @model_validator(mode="after")
    def valid_counts(self):
        if self.failed > self.requests:
            raise ValueError("Unexpected CI region counts.")
        return self


class CiEvidence(EvidenceModel):
    journey_buckets: dict[Label, BucketCounts] = Field(default_factory=dict, max_length=64)
    failed_checks_by_scope: list[ScopedFailure] = Field(default_factory=list, max_length=128)
    checks_by_scope: list[ScopedCheck] = Field(default_factory=list, max_length=128)
    version: Literal[1]
    samples: list[Sample] = Field(max_length=120)
    per_endpoint: list[Endpoint] = Field(max_length=64)
    checks: list[Check] = Field(max_length=128)
    sampled_percentiles: bool
    omitted_labels: bool
    # Written by scripts/merge_k6.py when one test was split over several machines (S3).
    parts: Annotated[int, Field(ge=1, le=20)] | None = None
    approximate_metrics: list[Annotated[str, Field(max_length=512)]] = Field(default_factory=list, max_length=1000)
    missing_parts: list[Annotated[str, Field(max_length=255)]] = Field(default_factory=list, max_length=20)
    # F3: the part's own region, or every region's numbers after a merge.
    region: RegionName | None = None
    segment: Annotated[str, Field(pattern=r"^[0-9/]{1,13}:[0-9/]{1,13}$")] | None = None
    started_at: Number | None = None
    regions: list[RegionResult] = Field(default_factory=list, max_length=6)  # 5 plus "unknown"
    start_spread_s: Number | None = None
    # F5: k6 exited 108 (the script stopped the test, e.g. its unique data rows ran out).
    stopped_reason: Literal["aborted"] | None = None

    @model_validator(mode="after")
    def valid_order(self):
        if any(a.t > b.t for a, b in zip(self.samples, self.samples[1:], strict=False)):
            raise ValueError("Unexpected CI timeline order.")
        return self

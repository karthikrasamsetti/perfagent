"""Strict, bounded optional evidence embedded by the POSIX CI collector."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Number = Annotated[float, Field(ge=0, le=2**53, allow_inf_nan=False)]
Count = Annotated[int, Field(ge=0, le=2**53)]
Label = Annotated[str, Field(min_length=1, max_length=128)]


class EvidenceModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Sample(EvidenceModel):
    t: Number
    rps: Number
    p95: Number | None
    err: Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)] | None
    active_vus: Count | None
    dropped_iterations: Count


class Endpoint(EvidenceModel):
    name: Label
    requests: Count
    failed: Count
    checks_failed: Count | None
    p95_ms: Number
    avg_ms: Number
    retained: Annotated[int, Field(ge=1, le=2048)]

    @model_validator(mode="after")
    def valid_counts(self):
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


class CiEvidence(EvidenceModel):
    version: Literal[1]
    samples: list[Sample] = Field(max_length=120)
    per_endpoint: list[Endpoint] = Field(max_length=64)
    checks: list[Check] = Field(max_length=128)
    sampled_percentiles: bool
    omitted_labels: bool

    @model_validator(mode="after")
    def valid_order(self):
        if any(a.t > b.t for a, b in zip(self.samples, self.samples[1:])):
            raise ValueError("Unexpected CI timeline order.")
        return self

"""Load from several regions (F3): checked region settings and each machine's share of the load.

Regions belong to the exported framework. Their runner labels and pool names are written into
the CI files as fixed values, so they are checked strictly here. Every rule keeps a value safe
inside a YAML double-quoted string and inside job IDs and artifact names.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

MAX_REGIONS = 5
MAX_MACHINES = 20

RegionName = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,23}$")]
RunnerLabel = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
PoolName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9]([A-Za-z0-9 ._-]{0,62}[A-Za-z0-9])?$")]

HOSTED_LABEL_PREFIXES = ("ubuntu-", "windows-", "macos-")


class LoadRegion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: RegionName
    github_runs_on: list[RunnerLabel] = Field(default_factory=list, max_length=3)
    azure_pool: PoolName | None = None
    weight: int = Field(default=1, ge=1, le=10)
    machines: int = Field(default=1, ge=1, le=10)

    @field_validator("name")
    @classmethod
    def not_reserved(cls, value):
        if value == "all":
            raise ValueError("'all' is reserved; choose another region name")
        return value

    @field_validator("github_runs_on")
    @classmethod
    def unique_labels(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Each runner label once only")
        return values

    @field_validator("azure_pool")
    @classmethod
    def not_hosted_pool(cls, value):
        if value is not None and value.strip().casefold() == "microsoft-hosted":
            raise ValueError("Microsoft-hosted agents cannot be placed in a region; name your own agent pool")
        return value

    @property
    def job_id(self) -> str:
        """Azure job ID: names have no underscores, so two regions never share one."""
        return "performance_" + self.name.replace("-", "_")


class LoadRegions(BaseModel):
    regions: list[LoadRegion] = Field(default_factory=list, max_length=MAX_REGIONS)

    @model_validator(mode="after")
    def valid_set(self):
        names = [region.name for region in self.regions]
        if len(set(names)) != len(names):
            raise ValueError("Region names must be unique")
        if sum(region.machines for region in self.regions) > MAX_MACHINES:
            raise ValueError(f"All regions together can use at most {MAX_MACHINES} machines")
        return self


def parse_regions(raw) -> list[LoadRegion]:
    """Check stored or submitted regions. Raises ValueError (pydantic's) on any bad value."""
    return LoadRegions.model_validate({"regions": raw or []}).regions


def require_runners(regions: list[LoadRegion], ci) -> None:
    """Every region needs a runner for each CI system that uses regions."""
    ci = {item.lower() for item in ci}
    for region in regions:
        if "github" in ci and not region.github_runs_on:
            raise ValueError(f"Region {region.name} needs GitHub runner labels")
        if "azure" in ci and not region.azure_pool:
            raise ValueError(f"Region {region.name} needs an Azure agent pool")


def region_parts(regions: list[LoadRegion]) -> tuple[list[dict], str]:
    """Each machine's execution segment, in order, and the shared segment sequence.

    A region gets weight / total weight of the load, split evenly over its machines.
    """
    total = sum(region.weight for region in regions)
    parts, bounds, start, number = [], [Fraction(0)], Fraction(0), 1
    for index, region in enumerate(regions):
        share = Fraction(region.weight, total)
        for machine in range(region.machines):
            last = index == len(regions) - 1 and machine == region.machines - 1
            end = Fraction(1) if last else start + share / region.machines
            parts.append({"part": number, "region": region.name, "segment": f"{_frac(start)}:{_frac(end)}"})
            bounds.append(end)
            start, number = end, number + 1
    return parts, ",".join(_frac(bound) for bound in bounds)


def _frac(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"


def region_warnings(regions: list[LoadRegion], ci, peak_users: int | None = None) -> list[str]:
    """Things worth knowing at export that do not stop it."""
    if not regions:
        return []
    ci = {item.lower() for item in ci}
    warnings = []
    if ci & {"jenkins", "gitlab"}:
        warnings.append("Regions apply to GitHub Actions and Azure Pipelines only; Jenkins and GitLab ignore them.")
    if "github" in ci:
        for region in regions:
            if any(label.startswith(HOSTED_LABEL_PREFIXES) for label in region.github_runs_on):
                warnings.append(f"Region {region.name} uses a GitHub-hosted label, which does not choose a region.")
        labels = [tuple(sorted(region.github_runs_on)) for region in regions]
        if len(set(labels)) != len(labels):
            warnings.append("Two regions use the same GitHub runner labels, so they may run in the same place.")
    if "azure" in ci:
        pools = [(region.azure_pool or "").casefold() for region in regions]
        if len(set(pools)) != len(pools):
            warnings.append("Two regions use the same Azure agent pool, so they may run in the same place.")
    if peak_users:
        parts, _ = region_parts(regions)
        for part in parts:
            start, end = (Fraction(value) for value in part["segment"].split(":"))
            if peak_users * (end - start) < 1:
                warnings.append(f"Region {part['region']} gets no users at {peak_users} peak users.")
                break
    return warnings

"""What each script generator supports, in plain words the UI can show.

k6 is PerfAgent's primary tool: it is the only one with a built-in runner, Verify,
smoke tests, Git export and release decisions. Locust, JMeter and Gatling output is
experimental: the scripts are a reviewed starting point to run in that tool, and
the gaps below say what to check by hand. Keep this list in step with
docs/guides/generators.md and the renderers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class ToolInfo:
    tool: str
    label: str
    filename: str
    primary: bool = False
    experimental: bool = False
    runs_in_perfagent: bool = False
    summary: str = ""
    known_gaps: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict:
        data = asdict(self)
        data["known_gaps"] = list(self.known_gaps)
        return data


_COMMON_GAPS = (
    "Request-rate (arrival-rate) schedules and k6-only executors are not supported; "
    "generation stops with an error instead.",
    "PerfAgent cannot run, verify, smoke-test or export this script to Git; run it in the tool itself.",
    "Release decisions and baselines only use k6 results.",
    "Browser checks (pages, journeys and their pass rules) are only in the k6 script.",
    "WebSocket steps are k6 only; generation stops with an error for a plan that has them.",
    "gRPC steps are k6 only; generation stops with an error for a plan that has them.",
)

TOOLS: dict[str, ToolInfo] = {
    "k6": ToolInfo(
        tool="k6",
        label="k6",
        filename="loadtest.js",
        primary=True,
        runs_in_perfagent=True,
        summary="Primary tool. Every plan feature is supported, and PerfAgent can verify, "
        "run, smoke-test and export the script to Git.",
    ),
    "locust": ToolInfo(
        tool="locust",
        label="Locust (experimental)",
        filename="locustfile.py",
        experimental=True,
        summary="Each journey runs its steps in order, with captured values, checks, think "
        "time, headers and data-file rows. Review before relying on it.",
        known_gaps=_COMMON_GAPS
        + (
            "Pass/fail rules are checked once, when Locust stops, from Locust's own "
            "statistics (p95/p99/average/max response time and error rate only). Rules for one "
            "step use that step's statistics; journey and tag rules are not checked and are "
            "listed when the run ends.",
            "The bot protection bypass header is read from its environment variable where Locust runs.",
            "Realistic fake data (names, cities, phone numbers) uses a small built-in list, "
            "not the k6 helpers, so values differ.",
            "Unique data rows are shared per Locust worker process; distributed runs can reuse rows.",
            "Think time is applied after every step, including the last one in a journey.",
        ),
    ),
    "jmeter": ToolInfo(
        tool="jmeter",
        label="JMeter (experimental)",
        filename="loadtest.jmx",
        experimental=True,
        summary="One thread group per journey with an HTTP sampler per step. Captures, "
        "headers and most checks need to be added in JMeter.",
        known_gaps=_COMMON_GAPS
        + (
            "Captured values (extract) are not wired up: later steps reference ${name} "
            "JMeter variables you must define, for example with a JSON Extractor.",
            "Plan headers (including authorization) and data files are not added; add an "
            "HTTP Header Manager and a CSV Data Set Config. The bot protection bypass header "
            "is added and reads its value from a property: run JMeter with -J<NAME>=value.",
            "Think time is not added between steps.",
            "File uploads (multipart bodies) are not translated; the step sends no file.",
            "Ramp-up uses one linear ramp over 20% of the duration instead of the plan's stages.",
            "JSON field checks become 'response contains' text checks (equals and exists only); "
            "response-time and JSON comparison checks are not translated and are listed in a "
            "disabled assertion on the step.",
            "Pass/fail rules (thresholds) are not added.",
        ),
    ),
    "gatling": ToolInfo(
        tool="gatling",
        label="Gatling (experimental)",
        filename="LoadSimulation.scala",
        experimental=True,
        summary="One Gatling scenario per journey with pauses and basic checks. Captures, "
        "headers and data need to be added in Gatling.",
        known_gaps=_COMMON_GAPS
        + (
            "Captured values (extract) are not saved: later steps reference #{name} session "
            "values you must set, for example with jsonPath(...).saveAs(...).",
            "Plan headers (including authorization) and data files are not added; add them "
            "to the HTTP protocol and a feeder. The bot protection bypass header is added and "
            "reads its value from the environment.",
            "${uuid}, ${timestamp} and ${randomInt(a,b)} become Gatling EL functions; other "
            "generated values such as ${randomEmail} become #{name} session references that need a feeder.",
            "Injection is one ramp over 20% of the duration instead of the plan's stages.",
            "Status, body text, response time and JSON field checks are translated; a check "
            "with no Gatling equivalent is listed in a comment on the step.",
            "Pass/fail rules (thresholds) are not added as Gatling assertions.",
            "File uploads (multipart bodies) are not translated; the step sends no file.",
        ),
    ),
}


def tool_info(tool: str) -> ToolInfo | None:
    return TOOLS.get((tool or "").lower())


def tool_details(tools: list[str]) -> list[dict]:
    """Details for each supported tool, in the order given."""
    return [TOOLS[t].as_dict() for t in tools if t in TOOLS]


def experimental_header(tool: str, comment: str) -> str:
    """A comment block marking a generated file experimental and listing its gaps."""
    info = TOOLS[tool]
    lines = [
        f"EXPERIMENTAL: PerfAgent's {info.tool} output is experimental. k6 is the primary tool.",
        "Review this file before relying on it. Known gaps:",
        *[f"  - {gap}" for gap in info.known_gaps],
    ]
    prefix = f"{comment} " if comment else ""
    return "\n".join(f"{prefix}{line}".rstrip() for line in lines) + "\n"

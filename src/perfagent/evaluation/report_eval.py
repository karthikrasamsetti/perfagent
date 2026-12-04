"""Evaluate the quality of an AI-written report narrative — deterministically.

The single most important check: every number the AI states in the narrative must
trace to a real computed metric. A figure in the text that isn't in the actual
results is a hallucination, and this catches it.

This is the "how do we know the report is trustworthy" answer: the verdict and the
metrics are computed by code; this verifies the AI only *described* those numbers
and did not invent any.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Numbers that are always acceptable in prose regardless of the metrics
# (percentile labels, common round references). Kept deliberately small.
_ALWAYS_OK = {"50", "90", "95", "99", "100", "0", "1", "2", "3", "5", "10"}

_NUMBER = re.compile(r"\d+(?:\.\d+)?")

# Patterns whose embedded digits must NOT be treated as performance figures.
_URLS = re.compile(r"https?://[^\s]+")
_HOSTS = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){1,3}(?::\d+)?\b")   # IPs / ip:port
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}[T ][\d:.+-]+")               # timestamps
_ENGINE = re.compile(r"\bk6\b", re.IGNORECASE)
_HTTP_STATUS = re.compile(r"\bHTTP\s+([1-5]\d{2})\b", re.IGNORECASE)
_CAUSE_CLAIM = re.compile(r"\b(?:root cause (?:was|is)|(?:was|were) caused by|"
                          r"(?:was|were) due to)\b", re.IGNORECASE)
_HYPOTHESIS = re.compile(r"\b(?:whether|could|might|may|if)\b", re.IGNORECASE)
_VERDICT_CLAIM = re.compile(r"\b(?:test|run)\s+(?:has\s+)?(passed|failed)\b(?!\s+to\b)", re.IGNORECASE)
_P95_VALUE = re.compile(r"\bp95(?: latency)?\s*(?::|was|reached|measured|of|at)\s*\d+(?:\.\d+)?\s*ms\b", re.IGNORECASE)
_ERROR_VALUE = re.compile(r"\b(?:error rate\s*(?::|was|reached|measured|of|at)\s*\d+(?:\.\d+)?\s*%|"
                          r"\d+(?:\.\d+)?\s*%\s+errors\b)", re.IGNORECASE)


def _strip_non_metrics(text: str) -> str:
    text = _URLS.sub(" ", text)
    text = _ISO.sub(" ", text)
    text = _HOSTS.sub(" ", text)
    return _ENGINE.sub(" ", text)




@dataclass
class ReportEvaluation:
    unsupported_numbers: list[str] = field(default_factory=list)
    total_numbers: int = 0
    unsupported_claims: list[str] = field(default_factory=list)

    @property
    def hallucinated(self) -> int:
        return len(self.unsupported_numbers)

    @property
    def grounded(self) -> bool:
        return self.hallucinated == 0 and not self.unsupported_claims

    def summary(self) -> dict:
        return {
            "grounded": self.grounded,
            "numbers_in_text": self.total_numbers,
            "hallucinated": self.hallucinated,
            "unsupported": self.unsupported_numbers,
            "unsupported_claims": self.unsupported_claims,
        }


def _allowed_numbers(snapshot: dict, verdict: dict) -> set[str]:
    """Every numeric value that legitimately appears in the computed results."""
    allowed: set[str] = set(_ALWAYS_OK)

    def add(x):
        if isinstance(x, bool) or x is None:
            return
        if isinstance(x, (int, float)):
            # add several string forms: int, one-decimal, two-decimal, and pct
            allowed.add(str(int(x)) if float(x).is_integer() else str(x))
            allowed.add(f"{x:.0f}")
            allowed.add(f"{x:.1f}")
            allowed.add(f"{x:.2f}")
            # error_rate as a percentage (0.0 -> 0.00, 0.01 -> 1.00 / 1)
            allowed.add(f"{x * 100:.0f}")
            allowed.add(f"{x * 100:.1f}")
            allowed.add(f"{x * 100:.2f}")

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        else:
            add(v)

    walk(snapshot)
    walk(verdict)
    return allowed


def evaluate_report(narrative_text: str, snapshot: dict, verdict: dict) -> ReportEvaluation:
    """Check reported figures, HTTP statuses and explicit claims of proven causes."""
    from perfagent.analyzer.report_evidence import status_breakdown

    statuses = status_breakdown(snapshot)
    allowed = _allowed_numbers(snapshot, verdict)
    allowed.update(str(row["percent"]) for row in statuses)
    # Strip things whose digits are not performance figures: URLs/hosts, IP:port,
    # and ISO timestamps. Otherwise '127.0.0.1:8000' looks like fabricated numbers.
    cleaned = _strip_non_metrics(narrative_text)
    seen_statuses = set(_HTTP_STATUS.findall(cleaned))
    known_statuses = {row["status"] for row in statuses if row["count"] > 0}
    claims = [f"Unobserved HTTP status {code}" for code in sorted(seen_statuses - known_statuses)]
    if (snapshot.get("latency") or {}).get("p95_ms") is None and _P95_VALUE.search(cleaned):
        claims.append("p95 latency was unavailable")
    if snapshot.get("error_rate") is None and _ERROR_VALUE.search(cleaned):
        claims.append("Error rate was unavailable")
    passed = verdict.get("overall_passed")
    expected = "passed" if passed is True else "failed" if passed is False else None
    if any(claim.lower() != expected for claim in _VERDICT_CLAIM.findall(cleaned)):
        claims.append("The stated test outcome differs from the computed verdict")
    if any(not _HYPOTHESIS.search(sentence[:claim.start()])
           for sentence in re.split(r"(?<=[.!?])\s+|\n", cleaned)
           for claim in _CAUSE_CLAIM.finditer(sentence)):
        claims.append("A cause was stated as proven")
    found = _NUMBER.findall(_HTTP_STATUS.sub(" ", cleaned))
    unsupported = []
    for token in found:
        # normalise: strip trailing .0 for comparison convenience
        candidates = {token}
        try:
            f = float(token)
            candidates.add(str(int(f)) if f.is_integer() else token)
            candidates.add(f"{f:.1f}")
            candidates.add(f"{f:.2f}")
            candidates.add(f"{f:.0f}")
        except ValueError:
            pass
        if not (candidates & allowed):
            unsupported.append(token)
    return ReportEvaluation(unsupported_numbers=unsupported, total_numbers=len(found),
                            unsupported_claims=claims)

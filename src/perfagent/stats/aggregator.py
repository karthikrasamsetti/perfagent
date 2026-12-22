"""Deterministic metrics aggregation — code owns every number.

Consumes k6's raw metric points and computes the live/final figures the UI shows:
request counts, error rate, throughput, and latency percentiles. No LLM touches
any of this. Percentiles use numpy for correctness.

Error rate reflects BOTH transport failures (http_req_failed) AND failed checks /
assertions (the custom `errors` metric and the per-check pass/fail). A response that
returns HTTP 200 but fails a content assertion (e.g. the body contains "<Error>") is an
error — otherwise assertions would be decorative. We take the worst of the signals so a
failed assertion always counts toward the verdict.
"""

from __future__ import annotations

import time
from collections import Counter, defaultdict

from perfagent.stats.samples import Samples
from perfagent.stats.timeline import Timeline, latency_histogram

_HTTP_PHASES = {
    "http_req_blocked",
    "http_req_connecting",
    "http_req_tls_handshaking",
    "http_req_waiting",
    "http_req_receiving",
}


# k6 browser metrics kept per page (scenario tag pa_page); short names for the snapshot.
_PAGE_METRICS = {
    "browser_web_vital_lcp": "lcp",
    "browser_web_vital_fcp": "fcp",
    "browser_web_vital_ttfb": "ttfb",
    "browser_web_vital_cls": "cls",
    "browser_web_vital_inp": "inp",
    "browser_http_req_duration": "resource",
}


# k6/ws metrics (plus PerfAgent's reply time and failed sessions), kept per WebSocket step.
_WS_TRENDS = {"ws_connecting": "connect", "ws_reply_time": "reply", "ws_session_duration": "session"}


class Aggregator:
    def __init__(self) -> None:
        # http_req_duration values (ms); bounded memory however long the run
        self._durations = Samples()
        self._window = Samples()  # since the last latency_window()
        self._steady_requests = None
        self._steady_buckets = Counter()
        self._journey_buckets = defaultdict(Counter)
        self._req_count = 0
        self._iterations = 0
        self._traffic_bytes: Counter = Counter()
        self._active_vus: int | None = None
        self._peak_vus: int | None = None
        self._status_codes: dict[str, Counter] = defaultdict(Counter)
        self._journeys: dict[str, Counter] = defaultdict(Counter)
        self._dropped_iterations = 0
        self._http_failed = 0  # http_req_failed (transport/status)
        self._errors = 0  # custom `errors` metric (status>=400 || !ok)
        self._checks_total = 0
        self._checks_passed = 0
        self._start = time.time()
        # per-endpoint (by k6 tag "name") latency + counts
        self._by_name: dict[str, dict] = {}
        # per request tag (k6 tags "pa_tag_*", from step tags) for tag pass rules
        self._by_tag: dict[str, dict] = {}
        # per browser page (k6 scenario tag "pa_page") for page speed
        self._by_page: dict[str, dict] = {}
        self._by_flow: dict[str, dict] = {}
        # per WebSocket step (k6 tag "name") and sessions overall, for the error rate
        self._by_ws: dict[str, dict] = {}
        self._ws_sessions = 0
        self._by_grpc: dict[str, dict] = {}
        self._grpc_calls = 0
        # per-check pass/fail (by check name) — for the UI "Checks" panel
        self._checks: dict[str, dict] = {}
        self._endpoint_check_failures: Counter = Counter()
        self._checks_by_scope: dict[tuple[str, str], list[int]] = {}
        self._failed_checks_by_scope = Counter()
        self._failure_examples = defaultdict(dict)
        self._phases: dict[str, dict[str, Samples]] = {}
        self.throttled = 0  # HTTP 429 responses (rate limited)
        self._bot_blocked: Counter = Counter()  # (vendor, request name) -> responses a WAF or CDN blocked (F6)
        self._window_started = self._start
        # per-interval series for the run charts (R5)
        self._timeline = Timeline()

    def add_point(self, obj: dict) -> None:
        metric = obj.get("metric")
        data = obj.get("data", {})
        value = data.get("value")
        tags = data.get("tags", {}) or {}
        name = tags.get("name", "(unnamed)")
        if value is None:
            return
        page = tags.get("pa_page")
        if page:
            # Browser users run beside the API load; keep their iterations and timings
            # out of the API throughput, error rate, checks and journeys.
            self._add_page_point(str(page), metric, value)
            return
        flow = tags.get("pa_flow")
        if flow:
            # Browser journeys too: their own breakdown, never the API figures.
            self._add_flow_point(str(flow), str(tags.get("pa_step") or ""), metric, value)
            return
        if metric == "perfagent_bot_blocked":
            self._bot_blocked[(str(tags.get("vendor") or "unknown"), name)] += int(value)
            return
        self._timeline.add_point(obj)
        if metric in _WS_TRENDS or metric in ("ws_session_failed", "ws_msgs_sent", "ws_msgs_received"):
            self._add_ws_point(name, metric, value)
        if metric in ("grpc_req_duration", "grpc_failed"):
            self._add_grpc_point(name, metric, value)

        journey = tags.get("scenario")
        if journey:
            count = self._journeys[journey]
            if metric in ("iterations", "dropped_iterations", "http_reqs", "http_req_failed"):
                count[metric] += int(value)
            elif metric == "checks":
                count["checks_passed" if value else "checks_failed"] += 1

        if metric in ("http_req_duration", "http_req_failed", "errors"):
            for key in tags:
                if key.startswith("pa_tag_"):
                    t = self._by_tag.setdefault(key, {"durations": Samples(), "count": 0, "failed": 0, "errors": 0})
                    if metric == "http_req_duration":
                        t["durations"].append(float(value))
                        t["count"] += 1
                    elif value:
                        t["failed" if metric == "http_req_failed" else "errors"] += int(value)

        if metric == "http_req_duration":
            self._durations.append(float(value))
            self._window.append(float(value))
            b = self._by_name.setdefault(name, {"durations": Samples(), "count": 0, "failed": 0})
            status = str(tags.get("status", ""))
            if status == "0" or (
                len(status) == 3 and status.isascii() and status.isdecimal() and 400 <= int(status) <= 599
            ):
                examples = self._failure_examples[name]
                if status not in examples and len(examples) < 8:
                    examples[status] = round(float(value), 3)
            b["durations"].append(float(value))
            b["count"] += 1

        elif metric in _HTTP_PHASES:
            self._phases.setdefault(name, {}).setdefault(metric, Samples()).append(float(value))

        elif metric in {"data_sent", "data_received"}:
            self._traffic_bytes[metric] += int(value)
        elif metric == "vus":
            self._active_vus = int(value)
            self._peak_vus = max(self._peak_vus or 0, self._active_vus)
        elif metric == "iterations":
            self._iterations += int(value)
        elif metric == "dropped_iterations":
            self._dropped_iterations += int(value)
        elif metric == "steady_http_requests":
            self._steady_requests = (self._steady_requests or 0) + int(value)
            bucket = tags.get("hold_bucket")
            if (
                isinstance(bucket, str)
                and bucket.isascii()
                and bucket.isdecimal()
                and len(bucket) <= 2
                and int(bucket) < 30
            ):
                self._steady_buckets[bucket] += int(value)
                if journey:
                    self._journey_buckets[journey][bucket] += int(value)
        elif metric == "http_reqs":
            self._req_count += int(value)
            status = str(tags.get("status", ""))
            if status.isascii() and status.isdigit() and len(status) <= 3:
                self._status_codes[name][status] += int(value)
            if status == "429":
                self.throttled += int(value)

        elif metric == "http_req_failed":
            if value:
                self._http_failed += int(value)
                b = self._by_name.setdefault(name, {"durations": Samples(), "count": 0, "failed": 0})
                b["failed"] += int(value)

        elif metric == "errors":
            # our custom Rate('errors'): 1 when status>=400 OR a check failed
            if value:
                self._errors += int(value)

        elif metric == "checks":
            # k6 emits one `checks` point per check evaluation; the check's name is in
            # tags.check, value is 1 (pass) or 0 (fail).
            self._checks_total += 1
            endpoint = tags.get("perfagent_endpoint")
            if endpoint:
                self._endpoint_check_failures[endpoint] += int(not value)
            check_name = tags.get("check", "(unnamed check)")
            c = self._checks.setdefault(check_name, {"passed": 0, "failed": 0})
            if endpoint:
                self._checks_by_scope.setdefault((endpoint, check_name), [0, 0])[0 if value else 1] += 1
            if value:
                self._checks_passed += 1
                c["passed"] += 1
            else:
                c["failed"] += 1
                if endpoint:
                    phase = tags.get("perfagent_phase")
                    if phase not in {"Ramp up", "Steady state", "Ramp down", "Graceful stop"}:
                        phase = ""
                    self._failed_checks_by_scope[(endpoint, check_name, phase)] += 1

    def _add_page_point(self, page: str, metric: str, value) -> None:
        entry = self._by_page.setdefault(
            page, {"visits": 0, "failed": 0, **{short: Samples() for short in _PAGE_METRICS.values()}}
        )
        if metric == "page_visit_failed":
            entry["visits"] += 1
            entry["failed"] += int(bool(value))
        elif metric in _PAGE_METRICS:
            entry[_PAGE_METRICS[metric]].append(float(value))

    def _add_flow_point(self, flow: str, step: str, metric: str, value) -> None:
        entry = self._by_flow.setdefault(
            flow,
            {
                "runs": 0,
                "failed": 0,
                "duration": Samples(),
                "steps": {},
                **{s: Samples() for s in ("lcp", "fcp", "ttfb", "cls")},
            },
        )
        if metric == "browser_journey_failed":
            entry["runs"] += 1
            entry["failed"] += int(bool(value))
        elif metric == "browser_journey_duration":
            entry["duration"].append(float(value))
        elif metric == "browser_step_duration" and step:
            entry["steps"].setdefault(step, Samples()).append(float(value))
        elif metric in _PAGE_METRICS and _PAGE_METRICS[metric] in entry:
            entry[_PAGE_METRICS[metric]].append(float(value))

    def _flow_rows(self) -> list[dict]:
        def pct(values: Samples, p: float, digits: int = 2):
            return round(values.percentile(p), digits) if values else None

        rows = []
        for flow, entry in sorted(self._by_flow.items()):
            rows.append(
                {
                    "journey": flow,
                    "runs": entry["runs"],
                    "failed": entry["failed"],
                    "p75_ms": pct(entry["duration"], 75),
                    "p95_ms": pct(entry["duration"], 95),
                    "lcp_p75_ms": pct(entry["lcp"], 75),
                    "fcp_p75_ms": pct(entry["fcp"], 75),
                    "ttfb_p75_ms": pct(entry["ttfb"], 75),
                    "cls_p75": pct(entry["cls"], 75, 4),
                    # Steps in the order they first finished, which is the journey's own order.
                    "steps": [
                        {"step": step, "count": len(values), "p75_ms": pct(values, 75), "p95_ms": pct(values, 95)}
                        for step, values in entry["steps"].items()
                    ],
                }
            )
        return rows

    def _add_ws_point(self, name: str, metric: str, value) -> None:
        entry = self._by_ws.setdefault(
            name,
            {"sessions": 0, "failed": 0, "sent": 0, "received": 0, **{key: Samples() for key in _WS_TRENDS.values()}},
        )
        if metric == "ws_session_failed":
            entry["sessions"] += 1
            entry["failed"] += int(bool(value))
            self._ws_sessions += 1
        elif metric == "ws_msgs_sent":
            entry["sent"] += int(value)
        elif metric == "ws_msgs_received":
            entry["received"] += int(value)
        else:
            entry[_WS_TRENDS[metric]].append(float(value))

    def _add_grpc_point(self, name: str, metric: str, value) -> None:
        entry = self._by_grpc.setdefault(name, {"calls": 0, "failed": 0, "durations": Samples()})
        if metric == "grpc_failed":
            entry["calls"] += 1
            entry["failed"] += int(bool(value))
            self._grpc_calls += 1
        else:
            entry["durations"].append(float(value))

    def _grpc_rows(self) -> list[dict]:
        rows = []
        for name, entry in sorted(self._by_grpc.items()):
            if not entry["calls"]:
                continue  # k6 gRPC metrics without a PerfAgent gRPC step
            durations = entry["durations"]
            rows.append(
                {
                    "step": name,
                    "calls": entry["calls"],
                    "failed": entry["failed"],
                    "error_rate": round(entry["failed"] / entry["calls"], 4),
                    "p50_ms": self._pctl(durations, 50) if durations else None,
                    "p95_ms": self._pctl(durations, 95) if durations else None,
                    "p99_ms": self._pctl(durations, 99) if durations else None,
                }
            )
        return rows

    def _ws_rows(self) -> list[dict]:
        rows = []
        for name, entry in sorted(self._by_ws.items()):
            if not entry["sessions"]:
                continue  # k6/ws metrics without a PerfAgent WebSocket step
            rows.append(
                {
                    "step": name,
                    "sessions": entry["sessions"],
                    "failed": entry["failed"],
                    "error_rate": round(entry["failed"] / entry["sessions"], 4),
                    "connect_p50_ms": self._pctl(entry["connect"], 50) if entry["connect"] else None,
                    "connect_p95_ms": self._pctl(entry["connect"], 95) if entry["connect"] else None,
                    "connect_p99_ms": self._pctl(entry["connect"], 99) if entry["connect"] else None,
                    "reply_p95_ms": self._pctl(entry["reply"], 95) if entry["reply"] else None,
                    "session_p95_ms": self._pctl(entry["session"], 95) if entry["session"] else None,
                    "msgs_sent": entry["sent"],
                    "msgs_received": entry["received"],
                }
            )
        return rows

    def _page_rows(self) -> list[dict]:
        rows = []
        for page, entry in sorted(self._by_page.items()):

            def pct(short: str, p: float, digits: int = 2, entry: dict = entry):
                values = entry[short]
                return round(values.percentile(p), digits) if values else None

            rows.append(
                {
                    "page": page,
                    "visits": entry["visits"],
                    "failed": entry["failed"],
                    "lcp_p75_ms": pct("lcp", 75),
                    "lcp_p95_ms": pct("lcp", 95),
                    "fcp_p75_ms": pct("fcp", 75),
                    "ttfb_p75_ms": pct("ttfb", 75),
                    "cls_p75": pct("cls", 75, 4),
                    "inp_p75_ms": pct("inp", 75),
                    "resource_p95_ms": pct("resource", 95),
                    "samples": {short: len(entry[short]) for short in ("lcp", "fcp", "ttfb", "cls", "inp")},
                }
            )
        return rows

    def latency_window(self, min_seconds: float) -> dict | None:
        """p95 of the requests completed since the previous window, once it spans min_seconds.

        Live samples otherwise hold running totals; windows let reports describe each stage.
        """
        now = time.time()
        if now - self._window_started < min_seconds:
            return None
        window = self._window
        result = {
            "seconds": round(now - self._window_started, 2),
            "requests": len(window),
            "p95": self._pctl(window, 95) if window else None,
        }
        self._window, self._window_started = Samples(), now
        return result

    def _pctl(self, values: Samples, p: float) -> float:
        if not values:
            return 0.0
        return round(values.percentile(p), 2)

    def _bot_rows(self) -> list[dict]:
        """Blocked responses by vendor and request, most first."""
        return [
            {"vendor": vendor, "name": name, "requests": count}
            for (vendor, name), count in sorted(self._bot_blocked.items(), key=lambda item: (-item[1], item[0]))
        ]

    def snapshot(self) -> dict:
        elapsed = max(0.001, time.time() - self._start)
        durations = self._durations
        n = len(durations)
        overall = durations.percentiles([50, 90, 95, 99]) if n else [0.0] * 4
        p50, p90, p95, p99 = (round(float(value), 2) for value in overall)

        # Error rate: the WORST of the available failure signals, so a failed
        # assertion (HTTP 200 but bad body) still counts.
        rates = []
        if self._req_count:
            rates.append(self._http_failed / self._req_count)  # transport failures
        if other := self._req_count + self._ws_sessions + self._grpc_calls:
            # custom errors (incl. !ok); WebSocket sessions and gRPC calls add one sample each
            rates.append(self._errors / other)
        if self._checks_total:
            rates.append((self._checks_total - self._checks_passed) / self._checks_total)  # overall check failure
        error_rate = max(rates) if rates else 0.0
        # "failed" shown to the user = failed requests (custom errors preferred, else http)
        failed = max(self._errors, self._http_failed)

        per_endpoint = []
        for name, b in sorted(self._by_name.items()):
            d = b["durations"]
            phases = self._phases.get(name, {})
            per_endpoint.append(
                {
                    "name": name,
                    "timing_phases": {
                        phase.removeprefix("http_req_"): {
                            "avg_ms": round(values.mean(), 2),
                            "p10_ms": self._pctl(values, 10),
                            "p95_ms": self._pctl(values, 95),
                        }
                        for phase, values in sorted(phases.items())
                    },
                    "requests": b["count"],
                    "failure_example_ms": self._failure_examples.get(name, {}),
                    "status_codes": dict(self._status_codes.get(name, {})),
                    "failed": b["failed"],
                    "checks_failed": self._endpoint_check_failures.get(name),
                    "p95_ms": self._pctl(d, 95),
                    "avg_ms": round(d.mean(), 2) if d else 0.0,
                }
            )

        per_tag = [
            {
                "tag": key,
                "requests": t["count"],
                "failed": max(t["failed"], t["errors"]),
                "p50_ms": self._pctl(t["durations"], 50),
                "p90_ms": self._pctl(t["durations"], 90),
                "p95_ms": self._pctl(t["durations"], 95),
                "p99_ms": self._pctl(t["durations"], 99),
                "avg_ms": round(t["durations"].mean(), 2) if t["durations"] else 0.0,
                "max_ms": round(t["durations"].max, 2) if t["durations"] else 0.0,
            }
            for key, t in sorted(self._by_tag.items())
        ]

        # per-check breakdown for the UI (failed checks first)
        checks = [
            {"name": k, "passed": v["passed"], "failed": v["failed"], "total": v["passed"] + v["failed"]}
            for k, v in self._checks.items()
        ]
        checks.sort(key=lambda c: (-c["failed"], c["name"]))

        return {
            "elapsed_s": round(elapsed, 1),
            "journey_buckets": {key: dict(counts) for key, counts in self._journey_buckets.items()},
            "checks_by_scope": [
                {"endpoint": endpoint, "check": check, "passed": passed, "failed": failed}
                for (endpoint, check), (passed, failed) in self._checks_by_scope.items()
            ],
            "failed_checks_by_scope": [
                {"endpoint": endpoint, "check": check, "phase": phase, "count": count}
                for (endpoint, check, phase), count in self._failed_checks_by_scope.most_common()
            ],
            **({"steady_buckets": dict(self._steady_buckets)} if self._steady_buckets else {}),
            **({"steady_requests": self._steady_requests} if self._steady_requests is not None else {}),
            "requests": self._req_count,
            "iterations": self._iterations,
            "active_vus": self._active_vus,
            "bytes_sent": self._traffic_bytes.get("data_sent"),
            "bytes_received": self._traffic_bytes.get("data_received"),
            "observed_peak_vus": self._peak_vus,
            "per_journey": [
                {
                    "name": name,
                    "requests": counts["http_reqs"],
                    "failed": counts["http_req_failed"],
                    "iterations": counts["iterations"],
                    "dropped_iterations": counts["dropped_iterations"],
                    "checks_failed": counts["checks_failed"],
                    "checks_passed": counts["checks_passed"],
                }
                for name, counts in sorted(self._journeys.items())
            ],
            "iterations_per_second": round(self._iterations / elapsed, 2),
            "dropped_iterations": self._dropped_iterations,
            "failed": failed,
            "error_rate": round(error_rate, 4),
            "rps": round(self._req_count / elapsed, 2),
            "checks_total": self._checks_total,
            "checks_passed": self._checks_passed,
            "checks": checks,
            "latency": {
                "samples": n,
                "avg_ms": round(durations.mean(), 2) if n else 0.0,
                "p50_ms": p50,
                "p90_ms": p90,
                "p95_ms": p95,
                "p99_ms": p99,
                "max_ms": round(durations.max, 2) if durations else 0.0,
            },
            "per_endpoint": per_endpoint,
            **({"per_tag": per_tag} if per_tag else {}),
            **({"per_page": self._page_rows()} if self._by_page else {}),
            **({"per_flow": self._flow_rows()} if self._by_flow else {}),
            **({"per_websocket": ws_rows} if (ws_rows := self._ws_rows()) else {}),
            **({"per_grpc": grpc_rows} if (grpc_rows := self._grpc_rows()) else {}),
            **({"bot_blocked": self._bot_rows()} if self._bot_blocked else {}),
            "latency_histogram": latency_histogram(durations) if n else None,
            "timeline": self._timeline.series(),
        }

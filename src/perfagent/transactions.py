"""Find the main business transactions and the traffic mix (G3).

Reads a client's traffic evidence (an access log, JSON lines, PerfAgent's aggregate CSV
or a HAR file), matches each request to an API route, drops noise (health checks,
static files, helpers), groups routes into plain-language transactions, finds the
busiest minute and hour, and works out each transaction's share of journeys. With an
explored journey (G2) it builds one journey per transaction, including only the
prerequisite steps that transaction needs.

Privacy: only method, route, status and time are kept from each line. Addresses, user
IDs, query values and bodies are dropped while reading; nothing is stored or sent to AI.
Deterministic: no AI.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

MAX_TRAFFIC_CHARS = 20_000_000

# ---------------------------------------------------------------- vocabulary
NOISE = [
    (
        re.compile(
            r"(^|/)(health|healthz|ready|readyz|live|livez|ping|status|metrics|actuator)(/|$)", re.I
        ),
        "Health or monitoring check",
    ),
    (
        re.compile(r"\.(js|mjs|css|map|png|jpe?g|gif|svg|ico|webp|avif|woff2?|ttf|eot)$", re.I),
        "Static file",
    ),
    (re.compile(r"(^|/)(favicon\.ico|robots\.txt|sitemap\.xml)$", re.I), "Static file"),
    (re.compile(r"(^|/)(admin|practice|internal|debug|__\w+)(/|$)", re.I), "Admin or test helper"),
    (re.compile(r"refresh", re.I), "Token refresh"),
]
SIGN_IN = re.compile(
    r"(login|log-in|signin|sign-in|session|authenticate|oauth/token|/token$)", re.I
)

# key, name, description, how to recognise it (method set, regex on the route)
KINDS = [
    (
        "sign_up",
        "Sign up",
        "New customers create an account.",
        {"POST"},
        re.compile(r"signup|sign-up|register", re.I),
    ),
    (
        "search",
        "Search",
        "Customers search the catalogue.",
        {"GET", "POST"},
        re.compile(r"(^|/)search(/|$)|[?&]q=", re.I),
    ),
    (
        "buy",
        "Buy",
        "Customers fill a cart and place an order.",
        {"POST", "PUT", "PATCH"},
        re.compile(r"(^|/)(carts?|baskets?|bags?|checkout|orders?|payments?|pay)(/|$)", re.I),
    ),
    (
        "order_status",
        "Check an order",
        "Customers look at an order they placed.",
        {"GET"},
        re.compile(r"(^|/)orders?(/|$)", re.I),
    ),
    (
        "cart_view",
        "Buy",
        "Customers fill a cart and place an order.",
        {"GET"},
        re.compile(r"(^|/)(carts?|baskets?|bags?|checkout)(/|$)", re.I),
    ),
    (
        "browse",
        "Browse products",
        "Customers look through lists and product pages.",
        {"GET"},
        re.compile(
            r"(^|/)(products?|items?|catalog(ue)?|categories|category|collections?|offers?|listings?)(/|$)",
            re.I,
        ),
    ),
    (
        "account",
        "View account",
        "Signed-in customers look at their account.",
        {"GET", "PUT", "PATCH"},
        re.compile(r"(^|/)(me|account|profile|users?)(/|$)", re.I),
    ),
]
# The request that marks one journey of each transaction (its "anchor").
ANCHORS = {
    "buy": [
        ("POST", re.compile(r"(^|/)(orders?|checkout)/?$", re.I)),
        ("POST", re.compile(r"(^|/)(carts?|baskets?)/?$", re.I)),
    ],
    "search": [("GET", re.compile(r"search", re.I)), ("POST", re.compile(r"search", re.I))],
    "browse": [
        (
            "GET",
            re.compile(r"(^|/)(products?|items?|catalog(ue)?|categories|collections?)/?$", re.I),
        )
    ],
    "order_status": [("GET", re.compile(r"orders?/\{", re.I))],
    "account": [("GET", re.compile(r"(me|account|profile)/?$", re.I))],
    "sign_up": [("POST", re.compile(r"signup|sign-up|register", re.I))],
}
ASSUMED_MIX = {"browse": 60, "search": 25, "buy": 10, "order_status": 3, "account": 2}
ID_SEGMENT = re.compile(
    r"^(\d+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{8,}|"
    r"(?=[A-Za-z0-9_-]{6,}$)(?=.*\d)(?=.*[A-Za-z])[A-Za-z0-9_-]+)$",
    re.I,
)


class TransactionsRequest(BaseModel):
    endpoints: list[dict] = Field(
        default_factory=list,
        max_length=500,
        description="The API's routes ({method, path}), from docs or Describe.",
    )
    journey: dict | None = Field(
        default=None, description="An explored journey (POST /api/explore)."
    )
    traffic_filename: str = Field(default="", max_length=200)
    traffic: str = Field(
        default="",
        max_length=MAX_TRAFFIC_CHARS,
        description="Access log, JSON lines, aggregate CSV or HAR, as text.",
    )
    busiest_hour: dict[str, int] = Field(
        default_factory=dict,
        description="When there is no traffic file: journeys of each transaction "
        "in the busiest hour, "
        "e.g. {'buy': 1200, 'search': 3000, 'browse': 9000}.",
    )


@dataclass
class Hit:
    method: str
    path: str
    at: datetime | None
    count: int = 1
    window_seconds: int = 0


# ---------------------------------------------------------------- reading traffic
_COMBINED = re.compile(
    r'^\S+ \S+ \S+ \[(?P<time>[^\]]+)\] "(?P<method>[A-Z]+) (?P<target>\S+)[^"]*" (?P<status>\d{3})'
)


def _parse_time(text: str) -> datetime | None:
    text = text.strip()
    for fmt in ("%d/%b/%Y:%H:%M:%S %z", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return datetime.strptime(text.replace("Z", "+0000"), fmt).astimezone(timezone.utc)
        except ValueError:
            pass
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _path_only(target: str) -> tuple[str, bool]:
    """The path of a URL or request target, and whether it had a q= search parameter."""
    parts = urlsplit(
        target
        if "://" in target
        else "http://x" + (target if target.startswith("/") else "/" + target)
    )
    return parts.path or "/", bool(re.search(r"(^|&)q=", parts.query))


def read_traffic(filename: str, text: str) -> tuple[str, list[Hit]]:
    """Recognise the format and return (source, hits). Raises ValueError with a readable message."""
    text = text.lstrip("﻿")
    stripped = text.lstrip()
    if not stripped:
        return "none", []
    if stripped.startswith("{") and '"log"' in stripped[:2000] and '"entries"' in stripped:
        har = json.loads(text)
        hits = []
        for entry in har.get("log", {}).get("entries", []):
            request = entry.get("request", {})
            path, searched = _path_only(request.get("url", ""))
            hits.append(
                Hit(
                    request.get("method", "GET").upper(),
                    path + ("?q=" if searched else ""),
                    _parse_time(entry.get("startedDateTime", "")),
                )
            )
        return "har", hits
    first = stripped.splitlines()[0].lower()
    if first.startswith("window_start") or (
        "route" in first and "requests" in first and "," in first
    ):
        hits = []
        for row in csv.DictReader(io.StringIO(stripped)):
            try:
                hits.append(
                    Hit(
                        row["method"].strip().upper(),
                        row["route"].strip(),
                        _parse_time(row["window_start"]),
                        int(float(row["requests"])),
                        int(float(row.get("window_seconds") or 60)),
                    )
                )
            except (KeyError, ValueError) as error:
                raise ValueError(
                    "The CSV needs window_start, window_seconds, method, route and requests."
                ) from error
        return "aggregate_csv", hits
    hits, source = [], ""
    for line in stripped.splitlines():
        line = line.strip()
        if not line:
            continue
        match = _COMBINED.match(line)
        if match:
            path, searched = _path_only(match["target"])
            hits.append(
                Hit(match["method"], path + ("?q=" if searched else ""), _parse_time(match["time"]))
            )
            source = source or "access_log"
            continue
        if line.startswith("{"):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            target = (
                row.get("path") or row.get("url") or row.get("uri") or row.get("request_uri") or ""
            )
            method = (row.get("method") or row.get("request_method") or "").upper()
            if not method and isinstance(row.get("request"), str) and " " in row["request"]:
                method, target = row["request"].split(" ")[:2]
            when = (
                row.get("time")
                or row.get("timestamp")
                or row.get("@timestamp")
                or row.get("time_local")
                or ""
            )
            if method and target:
                path, searched = _path_only(target)
                hits.append(
                    Hit(method.upper(), path + ("?q=" if searched else ""), _parse_time(str(when)))
                )
                source = source or "json_lines"
    if not hits:
        raise ValueError(
            "This file is not a recognised access log, JSON log, aggregate CSV or HAR."
        )
    return source, hits


# ---------------------------------------------------------------- routes
def _template_regex(path: str) -> re.Pattern:
    parts = [
        r"[^/]+" if re.fullmatch(r"\{[^}]+\}|\$\{[^}]+\}", seg) else re.escape(seg)
        for seg in path.strip("/").split("/")
        if seg
    ]
    return re.compile("^/" + "/".join(parts) + "/?$")


def _generic_route(path: str) -> str:
    return "/" + "/".join(
        "{id}" if ID_SEGMENT.match(seg) else seg for seg in path.strip("/").split("/") if seg
    )


class Routes:
    def __init__(self, endpoints: list[dict]):
        templates = []
        for ep in endpoints:
            method, path = str(ep.get("method", "GET")).upper(), str(ep.get("path", ""))
            if path.startswith("/"):
                path = re.sub(r"\$\{([^}]+)\}", r"{\1}", path)
                # Literal routes win over ones with parameters (/orders/mine before /orders/{id}).
                templates.append((path.count("{"), method, path, _template_regex(path)))
        self.templates = sorted(templates, key=lambda t: t[0])

    def route(self, method: str, path: str) -> str:
        bare = path.split("?")[0]
        for _, t_method, template, pattern in self.templates:
            if t_method == method and pattern.match(bare):
                return template
        return _generic_route(bare)


def classify(method: str, route: str, searched: bool = False) -> tuple[str, str, str]:
    """(key, name, description) for one route."""
    if searched and method == "GET":
        return KINDS[1][0], KINDS[1][1], KINDS[1][2]
    for key, name, description, methods, pattern in KINDS:
        if method in methods and pattern.search(route):
            return ("buy" if key == "cart_view" else key), name, description
    segment = next((s for s in route.strip("/").split("/") if s and not s.startswith("{")), "")
    return f"other_{segment or 'root'}", f"Other: /{segment}", f"Requests under /{segment}."


def _noise(method: str, route: str) -> str | None:
    if method in ("OPTIONS", "HEAD"):
        return "Browser preflight or HEAD request"
    for pattern, reason in NOISE:
        if pattern.search(route):
            return reason
    return None


def _anchor_rank(key: str, method: str, route: str) -> int | None:
    """Which of the transaction's anchor requests this is (0 = the best), or None."""
    return next(
        (i for i, (m, p) in enumerate(ANCHORS.get(key, [])) if method == m and p.search(route)),
        None,
    )


# ---------------------------------------------------------------- journeys per transaction
def _template_of(step: dict) -> str:
    return re.sub(r"\$\{([^}]+)\}", r"{\1}", step.get("path", ""))


def _needs(step: dict) -> set[str]:
    text = json.dumps({k: step.get(k) for k in ("path", "headers", "body", "query_params")})
    return set(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", text)) - {"uuid", "email", "password"}


def _gives(step: dict) -> set[str]:
    return {rule["var"] for rule in step.get("extract", []) or []}


def journeys_for(
    journey: dict,
    members: dict[str, set[tuple[str, str]]],
    weights: dict[str, float],
    names: dict[str, str],
) -> list[dict]:
    """One journey per transaction: its own steps plus only the earlier steps it depends on."""
    steps = journey.get("steps", [])
    out = []
    for key, weight in weights.items():
        if weight <= 0:
            continue
        own = [
            i
            for i, s in enumerate(steps)
            if (s.get("method", "GET").upper(), _template_of(s)) in members.get(key, set())
        ]
        if not own:
            continue
        chosen = set(own)
        missing = set().union(*(_needs(steps[i]) for i in own)) - set().union(
            *(_gives(steps[i]) for i in own)
        )
        while missing:
            provider = next(
                (i for i, s in enumerate(steps) if _gives(s) & missing and i not in chosen), None
            )
            if provider is None:
                break
            # Bring the provider's own transaction up to it too: placing an order needs the
            # cart to have an item, which no captured value says.
            home = next(
                (
                    k
                    for k, keys in members.items()
                    if (steps[provider].get("method", "GET").upper(), _template_of(steps[provider]))
                    in keys
                ),
                None,
            )
            for i in range(provider + 1):
                if i == provider or (
                    home
                    and (steps[i].get("method", "GET").upper(), _template_of(steps[i]))
                    in members[home]
                ):
                    chosen.add(i)
            missing = set().union(*(_needs(steps[i]) for i in chosen)) - set().union(
                *(_gives(steps[i]) for i in chosen)
            )
        picked = [json.loads(json.dumps(steps[i])) for i in sorted(chosen)]
        # Once-per-user steps must lead; at least one step must repeat.
        if all(s.get("once_per_user") for s in picked):
            continue
        out.append({"name": names[key], "weight": round(weight, 4), "steps": picked})
    return out


# ---------------------------------------------------------------- the analysis
def analyse(req: TransactionsRequest) -> dict:
    routes = Routes(
        req.endpoints
        + [
            {"method": s.get("method", "GET"), "path": s.get("path", "")}
            for s in (req.journey or {}).get("steps", [])
        ]
    )
    source, hits = (
        read_traffic(req.traffic_filename, req.traffic) if req.traffic.strip() else ("none", [])
    )

    per_route: Counter = Counter()
    ignored: dict[tuple[str, str], list] = {}
    per_minute: Counter = Counter()
    per_minute_route: dict[datetime, Counter] = defaultdict(Counter)
    for hit in hits:
        searched = hit.path.endswith("?q=")
        route = routes.route(hit.method, hit.path.removesuffix("?q="))
        reason = _noise(hit.method, route)
        if reason:
            ignored.setdefault((hit.method, route), [reason, 0])[1] += hit.count
            continue
        key = (hit.method, route + ("?q=" if searched and "search" not in route else ""))
        per_route[key] += hit.count
        if hit.at is not None:
            if hit.window_seconds and hit.window_seconds > 60:
                # Spread a longer window's count evenly over its minutes.
                minutes = hit.window_seconds // 60
                for m in range(minutes):
                    slot = (hit.at + timedelta(minutes=m)).replace(second=0, microsecond=0)
                    per_minute[slot] += hit.count / minutes
                    per_minute_route[slot][key] += hit.count / minutes
            else:
                slot = hit.at.replace(second=0, microsecond=0)
                scale = (
                    60 / hit.window_seconds if hit.window_seconds and hit.window_seconds < 60 else 1
                )
                per_minute[slot] += hit.count * scale
                per_minute_route[slot][key] += hit.count * scale

    # Busiest minute and busiest hour (a sliding 60-minute window).
    busiest_minute = max(per_minute.items(), key=lambda kv: kv[1]) if per_minute else None
    busiest_hour_start, busiest_hour_total = None, 0.0
    if per_minute:
        slots = sorted(per_minute)
        total, tail = 0.0, 0
        for start in slots:
            total += per_minute[start]
            while slots[tail] <= start - timedelta(minutes=60):
                total -= per_minute[slots[tail]]
                tail += 1
            if total > busiest_hour_total:
                busiest_hour_start, busiest_hour_total = slots[tail], total
    hour_routes: Counter = Counter()
    if busiest_hour_start is not None:
        for slot, counter in per_minute_route.items():
            if busiest_hour_start <= slot < busiest_hour_start + timedelta(hours=1):
                hour_routes.update(counter)
    basis = hour_routes or per_route

    # Group routes into transactions; count journeys by each transaction's anchor request.
    groups: dict[str, dict] = {}
    for (method, route), count in basis.items():
        searched = route.endswith("?q=")
        clean = route.removesuffix("?q=")
        if (
            method == "POST"
            and SIGN_IN.search(clean)
            and not re.search(r"signup|register", clean, re.I)
        ):
            groups.setdefault(
                "sign_in",
                {
                    "name": "Sign in",
                    "description": "Each customer signs in once.",
                    "routes": Counter(),
                    "anchors": Counter(),
                },
            )["routes"][(method, clean)] += count
            continue
        key, name, description = classify(method, clean, searched)
        group = groups.setdefault(
            key,
            {"name": name, "description": description, "routes": Counter(), "anchors": Counter()},
        )
        group["routes"][(method, clean)] += count
        rank = 0 if (searched and key == "search") else _anchor_rank(key, method, clean)
        if rank is not None:
            group["anchors"][rank] += count
    # Endpoints with no traffic still form transactions (shown with no share).
    for ep in req.endpoints + (req.journey or {}).get("steps", []):
        method, route = str(ep.get("method", "GET")).upper(), _template_of(ep)
        if not route.startswith("/") or _noise(method, route):
            continue
        if (
            method == "POST"
            and SIGN_IN.search(route)
            and not re.search(r"signup|register", route, re.I)
        ):
            groups.setdefault(
                "sign_in",
                {
                    "name": "Sign in",
                    "description": "Each customer signs in once.",
                    "routes": Counter(),
                    "anchors": Counter(),
                },
            )["routes"].setdefault((method, route), 0)
            continue
        key, name, description = classify(method, route)
        groups.setdefault(
            key,
            {"name": name, "description": description, "routes": Counter(), "anchors": Counter()},
        )["routes"].setdefault((method, route), 0)

    has_traffic = bool(basis)
    hour_seconds = 3600 if busiest_hour_start is not None else None
    if has_traffic:
        # A journey is counted by its best anchor request that has traffic (orders before carts).
        journeys = {
            k: (g["anchors"][min(g["anchors"])] if g["anchors"] else sum(g["routes"].values()))
            for k, g in groups.items()
            if k != "sign_in"
        }
        mix_source = "traffic"
    elif req.busiest_hour:
        journeys = {k: max(0, int(v)) for k, v in req.busiest_hour.items() if k in groups}
        hour_seconds = 3600
        mix_source = "answers"
    else:
        journeys = {k: ASSUMED_MIX.get(k, 1) for k in groups if k != "sign_in"}
        mix_source = "assumed"
    total_journeys = sum(journeys.values()) or 1
    weights = {k: v / total_journeys for k, v in journeys.items()}

    transactions = []
    for key, group in sorted(
        groups.items(), key=lambda kv: (kv[0] != "sign_in", -weights.get(kv[0], 0))
    ):
        share = weights.get(key)
        rate = None
        if (
            key != "sign_in"
            and hour_seconds
            and journeys.get(key) is not None
            and mix_source != "assumed"
        ):
            rate = round(journeys[key] / hour_seconds, 3)
        requests_here = sum(group["routes"].values())
        transactions.append(
            {
                "key": key,
                "name": group["name"],
                "description": group["description"],
                "endpoints": [
                    {"method": m, "path": p, "requests": int(round(c))}
                    for (m, p), c in sorted(group["routes"].items(), key=lambda kv: -kv[1])
                ],
                "share": None if share is None else round(share, 4),
                "journeys_per_second": rate,
                "requests": int(round(requests_here)),
                "evidence": _evidence(
                    key, group, share, journeys.get(key), mix_source, busiest_hour_start
                ),
            }
        )

    members = {t["key"]: {(e["method"], e["path"]) for e in t["endpoints"]} for t in transactions}
    names = {t["key"]: t["name"] for t in transactions}
    built = (
        journeys_for(req.journey, members, {k: w for k, w in weights.items()}, names)
        if req.journey
        else []
    )

    peak_rps = round(busiest_minute[1] / 60, 3) if busiest_minute else None
    hour_rps = round(busiest_hour_total / 3600, 3) if busiest_hour_start is not None else None
    return {
        "source": source,
        "mix_source": mix_source,
        "lines_read": len(hits),
        "busiest_minute": {
            "start": busiest_minute[0].isoformat(),
            "requests": int(round(busiest_minute[1])),
            "requests_per_second": peak_rps,
        }
        if busiest_minute
        else None,
        "busiest_hour": {
            "start": busiest_hour_start.isoformat(),
            "requests": int(round(busiest_hour_total)),
            "requests_per_second": hour_rps,
        }
        if busiest_hour_start is not None
        else None,
        "transactions": transactions,
        "ignored": [
            {"method": m, "path": p, "reason": r, "requests": int(round(c))}
            for (m, p), (r, c) in sorted(ignored.items(), key=lambda kv: -kv[1][1])
        ][:50],
        "journeys": built,
        "recommendation": _recommend(
            peak_rps,
            hour_rps,
            mix_source,
            sum(t["journeys_per_second"] or 0 for t in transactions if t["key"] != "sign_in"),
        ),
        "questions": []
        if mix_source != "assumed"
        else [
            {
                "key": t["key"],
                "question": "In your busiest hour, how many times do customers "
                f"{_verb(t['key'], t['name'])}?",
            }
            for t in transactions
            if t["key"] != "sign_in"
        ],
    }


def _verb(key: str, name: str) -> str:
    return {
        "buy": "place an order",
        "search": "search",
        "browse": "view products",
        "order_status": "check an order",
        "account": "open their account",
        "sign_up": "sign up",
    }.get(key, "use " + name.lower().removeprefix("other: "))


def _evidence(key, group, share, journeys, mix_source, hour_start) -> str:
    if key == "sign_in":
        return "Each virtual user signs in once; not counted in the mix."
    if share is None:
        return "No traffic for this transaction."
    pct = f"{share * 100:.0f}%"
    if mix_source == "traffic":
        if not journeys:
            return "No traffic for this in the busiest hour."
        when = " in the busiest hour" if hour_start else ""
        noun = {
            "browse": "product-list views",
            "search": "searches",
            "buy": "orders",
            "order_status": "order look-ups",
            "account": "account views",
            "sign_up": "sign-ups",
        }.get(key, "requests")
        return f"{pct} of journeys: {int(round(journeys)):,} {noun}{when}."
    if mix_source == "answers":
        return f"{pct} of journeys, from your busiest-hour numbers ({journeys:,})."
    return f"{pct} assumed. Replace it with your own numbers or a traffic file."


def _recommend(peak_rps, hour_rps, mix_source, hour_journeys_per_second=0.0) -> dict:
    if mix_source != "traffic" or peak_rps is None:
        return {
            "summary": "Upload traffic or give busiest-hour numbers "
            "to set a traffic target from evidence."
        }
    # Journeys started per second at the busiest minute: the busiest hour's journey rate,
    # scaled by how much busier that minute was than the hour's average.
    peak_journeys = round(hour_journeys_per_second * (peak_rps / hour_rps), 3) if hour_rps else None
    return {
        "peak_requests_per_second": peak_rps,
        "busiest_hour_requests_per_second": hour_rps,
        "peak_journeys_per_second": peak_journeys,
        "busiest_hour_journeys_per_second": round(hour_journeys_per_second, 3),
        "summary": (
            f"Test a peak at {peak_journeys:.2f} customer journeys per second "
            f"({peak_rps:.2f} requests per second, the busiest minute). "
            "For an ordinary release check, the busiest hour averaged "
            f"{hour_journeys_per_second:.2f} journeys per second."
        )
        if peak_journeys is not None
        else (f"Test a peak at {peak_rps:.2f} requests per second (the busiest minute)."),
    }

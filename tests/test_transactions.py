"""Find the main transactions and the traffic mix from real-looking traffic (G3)."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone

import pytest

from perfagent.runner.k6_binary import find_k6
from perfagent.transactions import Routes, TransactionsRequest, analyse, classify, read_traffic
from tests.test_explorer import _endpoints, _explore
from tests.test_practice_api_acceptance import _endpoint, _run, shop  # noqa: F401  (fixture)
from tests.test_run_reliability import setup  # noqa: F401  (isolated SQLite app fixture)

MIX = {"browse": 0.60, "search": 0.25, "buy": 0.10, "order_status": 0.05}
# Share of a day's journeys per hour (UTC): quiet at night, a peak at 20:00.
HOURS = [1, 1, 1, 1, 1, 2, 3, 5, 6, 6, 6, 6, 7, 6, 6, 6, 6, 7, 9, 12, 16, 11, 6, 3]


def _line(ip: str, at: datetime, method: str, target: str, status: int = 200) -> str:
    return (
        f'{ip} - - [{at:%d/%b/%Y:%H:%M:%S} +0000] "{method} {target} HTTP/1.1" {status} 512 '
        f'"https://shop.example/" "Mozilla/5.0"'
    )


def practice_log(days: int = 2, journeys_per_day: int = 6000, seed: int = 4) -> str:
    """Access-log lines for the practice shop with a known mix, curve and noise."""
    rng = random.Random(seed)
    start = datetime(2026, 11, 20, tzinfo=timezone.utc)
    lines = []
    for day in range(days):
        for hour, weight in enumerate(HOURS):
            count = round(journeys_per_day * weight / sum(HOURS))
            for _ in range(count):
                at = start + timedelta(days=day, hours=hour, seconds=rng.uniform(0, 3599))
                ip = f"10.0.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
                kind = rng.choices(list(MIX), weights=list(MIX.values()))[0]
                product = rng.randint(1, 50)
                if kind == "browse":
                    lines.append(_line(ip, at, "GET", f"/products?page={rng.randint(1, 3)}"))
                    lines.append(
                        _line(ip, at + timedelta(seconds=4), "GET", f"/products/{product}")
                    )
                elif kind == "search":
                    lines.append(
                        _line(ip, at, "GET", f"/search?q={rng.choice(['shoe', 'bag', 'watch'])}")
                    )
                    lines.append(
                        _line(ip, at + timedelta(seconds=3), "GET", f"/products/{product}")
                    )
                elif kind == "buy":
                    cart = f"c{rng.getrandbits(48):012x}"
                    lines.append(_line(ip, at, "POST", "/auth/login"))
                    lines.append(_line(ip, at + timedelta(seconds=2), "POST", "/carts", 201))
                    lines.append(
                        _line(ip, at + timedelta(seconds=3), "POST", f"/carts/{cart}/items", 201)
                    )
                    lines.append(_line(ip, at + timedelta(seconds=5), "GET", f"/carts/{cart}"))
                    lines.append(_line(ip, at + timedelta(seconds=9), "POST", "/orders", 201))
                else:
                    lines.append(_line(ip, at, "GET", f"/orders/o{rng.getrandbits(48):012x}"))
                if rng.random() < 0.3:
                    lines.append(_line(ip, at, "GET", "/static/app.3f9a.js"))
                    lines.append(_line(ip, at, "OPTIONS", "/orders", 204))
        for tick in range(0, 86400, 10):
            lines.append(
                _line("10.9.9.9", start + timedelta(days=day, seconds=tick), "GET", "/health")
            )
    lines.append(_line("10.9.9.9", start, "GET", "/practice/stats"))
    rng.shuffle(lines)
    return "\n".join(lines) + "\n"


def _shares(result) -> dict:
    return {t["key"]: t["share"] for t in result["transactions"] if t["share"] is not None}


def test_reads_combined_logs_json_lines_csv_and_har():
    log = _line(
        "1.2.3.4", datetime(2026, 1, 1, 12, tzinfo=timezone.utc), "GET", "/products/7?ref=home"
    )
    assert read_traffic("access.log", log)[0] == "access_log"
    jsonl = json.dumps({"time": "2026-01-01T12:00:00Z", "method": "get", "path": "/search?q=bag"})
    source, hits = read_traffic("app.jsonl", jsonl)
    assert source == "json_lines" and hits[0].method == "GET" and hits[0].path == "/search?q="
    csv_text = (
        "window_start,window_seconds,method,route,requests\n"
        "2026-01-10T12:00:00Z,60,GET,/products,720\n"
    )
    source, hits = read_traffic("traffic.csv", csv_text)
    assert source == "aggregate_csv" and hits[0].count == 720
    har = json.dumps(
        {
            "log": {
                "entries": [
                    {
                        "startedDateTime": "2026-01-01T12:00:00Z",
                        "request": {"method": "POST", "url": "https://x.test/orders"},
                    }
                ]
            }
        }
    )
    assert read_traffic("s.har", har)[0] == "har"
    with pytest.raises(ValueError, match="not a recognised"):
        read_traffic("notes.txt", "hello world")


def test_concrete_paths_match_the_api_routes_or_become_id_routes():
    routes = Routes(
        [{"method": "GET", "path": "/orders/{order_id}"}, {"method": "GET", "path": "/orders/mine"}]
    )
    assert routes.route("GET", "/orders/o4ff74e5894eb") == "/orders/{order_id}"
    assert routes.route("GET", "/orders/mine") == "/orders/mine"
    assert (
        routes.route("GET", "/users/12345/posts/3fa85f64-5717-4562-b3fc-2c963f66afa6")
        == "/users/{id}/posts/{id}"
    )
    assert routes.route("GET", "/products/shoes") == "/products/shoes"


def test_routes_group_into_plain_transactions():
    assert (
        classify("POST", "/orders")[1] == "Buy"
        and classify("POST", "/carts/{cart_id}/items")[1] == "Buy"
    )
    assert classify("GET", "/orders/{order_id}")[1] == "Check an order"
    assert (
        classify("GET", "/products/{id}")[1] == "Browse products"
        and classify("GET", "/search")[1] == "Search"
    )
    assert classify("GET", "/reviews/{id}")[1] == "Other: /reviews"


def test_a_week_of_logs_gives_the_busiest_hour_and_the_real_mix():
    result = analyse(
        TransactionsRequest(
            endpoints=_endpoints(), traffic_filename="access.log", traffic=practice_log()
        )
    )
    assert result["source"] == "access_log" and result["mix_source"] == "traffic"
    hour = datetime.fromisoformat(result["busiest_hour"]["start"])
    assert hour.hour in (19, 20), result["busiest_hour"]
    assert (
        result["busiest_minute"]["requests_per_second"]
        > result["busiest_hour"]["requests_per_second"]
        > 0
    )
    shares = _shares(result)
    for key, expected in MIX.items():
        assert abs(shares[key] - expected) <= 0.02, (key, shares)
    ignored = {(i["method"], i["path"]): i["reason"] for i in result["ignored"]}
    assert ignored[("GET", "/health")] == "Health or monitoring check"
    assert ("GET", "/static/app.3f9a.js") in ignored and ("OPTIONS", "/orders") in ignored
    assert ignored[("GET", "/practice/stats")] == "Admin or test helper"
    buy = next(t for t in result["transactions"] if t["key"] == "buy")
    assert {e["path"] for e in buy["endpoints"]} >= {"/carts", "/carts/{cart_id}/items", "/orders"}
    assert "orders in the busiest hour" in buy["evidence"]
    assert (
        result["transactions"][0]["key"] == "sign_in" and result["transactions"][0]["share"] is None
    )
    assert "requests per second" in result["recommendation"]["summary"]


def test_without_traffic_the_mix_is_marked_assumed_and_questions_are_asked():
    result = analyse(TransactionsRequest(endpoints=_endpoints()))
    assert result["mix_source"] == "assumed" and result["busiest_hour"] is None
    assert any("place an order" in q["question"] for q in result["questions"])
    assert all("assumed" in t["evidence"] for t in result["transactions"] if t["share"] is not None)
    answered = analyse(
        TransactionsRequest(endpoints=_endpoints(), busiest_hour={"buy": 300, "browse": 2700})
    )
    assert answered["mix_source"] == "answers" and _shares(answered)["buy"] == 0.1
    assert next(t for t in answered["transactions"] if t["key"] == "buy")[
        "journeys_per_second"
    ] == round(300 / 3600, 3)


def test_each_transaction_gets_only_the_steps_it_needs(shop):  # noqa: F811
    explored = _explore(shop)["journey"]
    result = analyse(
        TransactionsRequest(endpoints=_endpoints(), journey=explored, traffic=practice_log(days=1))
    )
    journeys = {j["name"]: [s["name"] for s in j["steps"]] for j in result["journeys"]}
    buy = journeys["Buy"]
    assert buy[0] == "sign in" and "GET /products" in buy  # product_id comes from the product list
    assert buy.index("POST /carts/{cart_id}/items") < buy.index("POST /orders")
    assert not any(n.startswith(("GET /health", "GET /practice", "GET /search")) for n in buy)
    check = journeys["Check an order"]
    # Reading an order needs one placed, which needs a cart with an item in it.
    assert (
        check[-1] == "GET /orders/{order_id}"
        and "POST /orders" in check
        and "POST /carts/{cart_id}/items" in check
    )
    assert "POST /orders" not in journeys["Search"] and "GET /search" in journeys["Search"]
    weights = {j["name"]: j["weight"] for j in result["journeys"]}
    assert abs(weights["Browse products"] - 0.60) <= 0.03 and abs(weights["Buy"] - 0.10) <= 0.03


@pytest.mark.k6
@pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary")
def test_the_transaction_journeys_run_together_on_real_k6(setup, shop):  # noqa: F811
    client, engine, *_ = setup
    explored = _explore(shop, account_columns=["email", "password"])["journey"]
    result = analyse(
        TransactionsRequest(endpoints=_endpoints(), journey=explored, traffic=practice_log(days=1))
    )
    scenarios = [
        {
            "name": j["name"],
            "weight": j["weight"],
            "steps": j["steps"],
            "think_time": {"min_seconds": 0.1, "max_seconds": 0.3},
        }
        for j in result["journeys"]
        if j["name"] in ("Browse products", "Search", "Buy", "Check an order")
    ]
    run = _run(client, engine, shop, scenarios=scenarios)
    report, stats = run["report"], run["stats"]
    assert report["verdict"]["overall_passed"] is True, report["verdict"]
    assert stats["created"].get("orders", 0) >= 1
    assert not [k for k in stats["responses"] if k.split()[-1][0] in "45"], stats["responses"]
    assert _endpoint(report, "GET /search")["requests"] > 0


def test_rate_split_follows_weights_and_adds_up():
    from perfagent.api.app import _split_rate

    assert _split_rate(20, [0.6, 0.25, 0.1, 0.05]) == [12, 5, 2, 1]
    assert (
        sum(_split_rate(7, [0.6, 0.25, 0.1, 0.05])) == 7
        and min(_split_rate(4, [0.97, 0.01, 0.01, 0.01])) == 1
    )


def test_the_route_and_a_plan_with_one_journey_per_transaction(setup, shop):  # noqa: F811
    client, *_ = setup
    explored = _explore(shop)["journey"]
    found = client.post(
        "/api/transactions",
        json={
            "endpoints": _endpoints(),
            "journey": explored,
            "traffic_filename": "access.log",
            "traffic": practice_log(days=1),
        },
    )
    assert found.status_code == 200, found.text
    journeys = [
        j
        for j in found.json()["journeys"]
        if j["name"] in ("Browse products", "Search", "Buy", "Check an order")
    ]
    planned = client.post(
        "/api/plan",
        json={
            "target_base_url": shop,
            "goal": "Real mix",
            "max_users": 20,
            "duration_seconds": 60,
            "target_request_rate": 20,
            "endpoints": [{"method": "GET", "path": "/products"}],
            "explored_journeys": journeys,
        },
    )
    assert planned.status_code == 200, planned.text
    scenarios = planned.json()["load_model"]["scenarios"]
    assert [s["name"] for s in scenarios] == [j["name"] for j in journeys]
    rates = {s["name"]: s["target_request_rate"] for s in scenarios}
    assert sum(rates.values()) == 20 and rates["Browse products"] > rates["Buy"] >= 1
    too_low = client.post(
        "/api/plan",
        json={
            "target_base_url": shop,
            "goal": "x",
            "max_users": 5,
            "duration_seconds": 30,
            "target_request_rate": 2,
            "endpoints": [{"method": "GET", "path": "/products"}],
            "explored_journeys": journeys,
        },
    )
    assert too_low.status_code == 422 and "at least 4" in too_low.json()["detail"]
    bad = client.post("/api/transactions", json={"traffic": "just some notes"})
    assert bad.status_code == 422 and "not a recognised" in bad.json()["detail"]


def test_peak_is_also_given_as_customer_journeys_per_second():
    result = analyse(TransactionsRequest(endpoints=_endpoints(), traffic=practice_log(days=1)))
    rec = result["recommendation"]
    hour_journeys = sum(t["journeys_per_second"] or 0 for t in result["transactions"])
    assert rec["busiest_hour_journeys_per_second"] == round(hour_journeys, 3)
    expected = (
        hour_journeys * rec["peak_requests_per_second"] / rec["busiest_hour_requests_per_second"]
    )
    assert abs(rec["peak_journeys_per_second"] - expected) < 0.01
    assert "customer journeys per second" in rec["summary"]

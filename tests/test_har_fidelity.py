"""GAPS: HAR imports keep the query, useful headers and form bodies, and only the site under test."""

from __future__ import annotations

import json

from perfagent.importers.endpoints import parse_har


def _entry(method, url, *, headers=None, post=None, query=None, mime="application/json", status=200, body=None):
    request = {"method": method, "url": url, "headers": headers or [], "queryString": query or []}
    if post is not None:
        request["postData"] = post
    content = {"mimeType": mime, "text": json.dumps(body) if body is not None else ""}
    return {"request": request, "response": {"status": status, "headers": [], "content": content}}


def _har(*entries):
    return json.dumps({"log": {"entries": list(entries)}})


def test_query_headers_and_form_bodies_are_kept_and_browser_noise_dropped():
    result = parse_har(
        _har(
            _entry(
                "GET",
                "https://shop.test/api/products?page=2&sort=price",
                query=[{"name": "page", "value": "2"}, {"name": "sort", "value": "price"}],
                headers=[
                    {"name": "Accept", "value": "application/json"},
                    {"name": "X-Tenant", "value": "acme"},
                    {"name": "User-Agent", "value": "Mozilla/5.0"},
                    {"name": "Cookie", "value": "session=abc"},
                    {"name": "Referer", "value": "https://shop.test/"},
                    {"name": "X-Api-Key", "value": "k-123456"},
                ],
                body=[],
            ),
            _entry(
                "POST",
                "https://shop.test/login",
                post={
                    "mimeType": "application/x-www-form-urlencoded",
                    "params": [{"name": "user", "value": "ada"}, {"name": "pass", "value": "pw"}],
                },
                mime="text/html",
            ),
        )
    )
    products, login = result.endpoints
    assert products.query_params == {"page": "2", "sort": "price"}
    assert products.headers == {"Accept": "application/json", "X-Tenant": "acme"}
    assert products.secret_headers == {"X-Api-Key": "k-123456"}  # shown masked in Review
    assert login.body_format == "form" and login.example_body == {"user": "ada", "pass": "pw"}


def test_other_sites_and_static_files_are_left_out():
    result = parse_har(
        _har(
            _entry("GET", "https://shop.test/api/cart", body={}),
            _entry("GET", "https://shop.test/api/cart", body={}),
            _entry("POST", "https://analytics.example/collect", body={}),
            _entry("GET", "https://shop.test/static/logo", mime="image/png"),
            _entry("GET", "https://cdn.example/font.ttf"),
        )
    )
    assert [(e.method, e.path) for e in result.endpoints] == [("GET", "/api/cart")]
    assert result.base_url == "https://shop.test"
    assert any("analytics.example" in warning and "only shop.test" in warning for warning in result.warnings)

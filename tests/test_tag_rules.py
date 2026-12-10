"""GAPS: pass rules scoped to a request tag cover every request with that tag."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from perfagent.analyzer.requirements import approved_requirements, threshold_ref
from perfagent.analyzer.verdict import evaluate
from perfagent.contracts.load_model import LoadModel, Threshold, tag_key
from perfagent.generator import render
from perfagent.stats.aggregator import Aggregator


def _model(**over) -> LoadModel:
    data = {
        "target_base_url": "https://shop.test",
        "scenarios": [
            {
                "name": "buy",
                "steps": [
                    {"name": "list", "path": "/products"},
                    {"name": "add", "method": "POST", "path": "/cart", "tags": ["writes"]},
                    {"name": "pay", "method": "POST", "path": "/orders", "tags": ["writes", "Money calls"]},
                ],
            }
        ],
        "load_profile": {"stages": [{"duration_seconds": 30, "target_users": 5}]},
        "thresholds": [
            {"metric": "p95_ms", "op": "<", "value": 500, "tag": "writes"},
            {"metric": "error_rate", "op": "<", "value": 0.01, "tag": "writes"},
        ],
    }
    data.update(over)
    return LoadModel.model_validate(data)


def test_tags_are_validated_and_rules_must_use_a_tag_in_the_plan():
    assert tag_key("Money calls") == "pa_tag_money_calls"
    with pytest.raises(ValidationError, match="request tag starts with a letter"):
        _model(scenarios=[{"name": "x", "steps": [{"name": "a", "path": "/", "tags": ["1bad"]}]}], thresholds=[])
    with pytest.raises(ValidationError, match="No request has the tag"):
        _model(thresholds=[{"metric": "p95_ms", "op": "<", "value": 1, "tag": "reads"}])
    with pytest.raises(ValidationError, match="not the check pass rate"):
        Threshold(metric="checks_rate", op=">", value=0.9, tag="writes")
    with pytest.raises(ValidationError, match="one request, one journey, one tag or one page"):
        Threshold(metric="p95_ms", op="<", value=1, step="a", tag="writes")
    # A rule without a tag serializes exactly as before.
    assert "tag" not in Threshold(metric="p95_ms", op="<", value=1).model_dump()
    assert "tags" not in _model().scenarios[0].steps[0].model_dump()


def test_k6_script_tags_requests_and_filters_thresholds_by_tag():
    _, script = render(_model(), "k6")
    assert "pa_tag_writes: '1'" in script and "pa_tag_money_calls: '1'" in script
    assert '"http_req_duration{pa_tag_writes:1}"' in script
    assert '"errors{pa_tag_writes:1}"' in script


def _point(metric, value, **tags):
    return {"metric": metric, "data": {"value": value, "tags": tags}}


def test_the_run_is_judged_on_every_tagged_request():
    agg = Aggregator()
    for i in range(20):
        agg.add_point(_point("http_req_duration", 100.0, name="list"))
        agg.add_point(_point("http_req_duration", 300.0 + i, name="add", pa_tag_writes="1"))
        agg.add_point(_point("http_req_duration", 900.0, name="pay", pa_tag_writes="1", pa_tag_money_calls="1"))
        agg.add_point(_point("http_req_failed", 0, name="pay", pa_tag_writes="1"))
    snapshot = agg.snapshot()
    writes = next(t for t in snapshot["per_tag"] if t["tag"] == "pa_tag_writes")
    assert writes["requests"] == 40 and writes["p95_ms"] == 900.0
    verdict = evaluate(_model(), snapshot)
    by_metric = {check["metric"]: check for check in verdict["checks"]}
    assert by_metric["p95_ms"]["tag"] == "writes" and by_metric["p95_ms"]["passed"] is False
    assert by_metric["error_rate"]["passed"] is True and verdict["overall_passed"] is False


def test_requirement_ids_of_rules_without_a_tag_are_unchanged():
    rule = Threshold(metric="p95_ms", op="<", value=500)
    assert threshold_ref(rule) == "threshold:p95_ms:test:"
    assert threshold_ref({"metric": "p95_ms", "tag": "writes"}) == "threshold:p95_ms:tag:writes"
    rows = approved_requirements(_model())
    assert all(row["tag"] == "writes" for row in rows)
    plain = approved_requirements(_model(thresholds=[{"metric": "p95_ms", "op": "<", "value": 500}]))
    assert "tag" not in plain[0]

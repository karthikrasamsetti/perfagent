"""R4: results from JMeter, Gatling and Locust become runs with the same report as k6."""

from __future__ import annotations

import json

import pytest
from sqlalchemy.orm import Session

from perfagent.db.models import PlanRow
from perfagent.importers.results import (
    ResultFileError,
    apply_pass_rules,
    convert_result_file,
    detect_tool,
    percentile,
    read_gatling,
    read_jmeter_csv,
    summarize,
)
from tests.test_projects import project
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture

JTL_HEADER = "timeStamp,elapsed,label,responseCode,responseMessage,threadName,success,bytes,allThreads\n"


def jtl(rows: int = 100, fail_every: int = 10) -> bytes:
    lines = [JTL_HEADER]
    for i in range(rows):
        label = "GET /products" if i % 2 == 0 else "POST /orders"
        failed = i % fail_every == 0
        code = "500" if failed else "200"
        lines.append(
            f"{1_700_000_000_000 + i * 100},{10 + i},{label},{code},OK,t-1,{str(not failed).lower()},512,{1 + i // 20}\n"
        )
    return "".join(lines).encode()


GATLING = "\n".join(
    [
        "RUN\tShopSimulation\tshop\t1700000000000\t \t3.9.5",
        "USER\tBuyers\tSTART\t1700000000000",
        "USER\tBuyers\tSTART\t1700000000100",
        "REQUEST\t\tList products\t1700000000000\t1700000000040\tOK\t ",
        "REQUEST\t\tList products\t1700000000500\t1700000000560\tOK\t ",
        "REQUEST\t\tPlace order\t1700000001000\t1700000001200\tKO\tstatus.find.in(200,201), but actually found 503",
        "USER\tBuyers\tEND\t1700000002000",
        "REQUEST\t\tPlace order\t1700000002500\t1700000002600\tOK\t ",
    ]
).encode()

LOCUST = (
    b"Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,Min Response Time,"
    b"Max Response Time,Average Content Size,Requests/s,Failures/s,50%,66%,75%,80%,90%,95%,98%,99%,99.9%,99.99%,100%\n"
    b"GET,/products,900,9,40,45.5,10,400,512,30,0.3,40,50,55,60,80,120,150,200,300,400,400\n"
    b"POST,/orders,100,1,90,95.0,30,800,128,3.3,0.03,90,100,110,120,150,220,300,400,800,800,800\n"
    b",Aggregated,1000,10,45,50.45,10,800,473,33.3,0.33,45,55,60,65,90,130,170,220,350,800,800\n"
)


def test_percentile_interpolates_like_k6():
    values = [float(v) for v in range(1, 101)]
    assert percentile(values, 50) == pytest.approx(50.5)
    assert percentile(values, 95) == pytest.approx(95.05)
    assert percentile([], 95) == 0


def test_formats_are_detected_from_their_content():
    assert detect_tool(b'{"metrics": {}}') == "k6"
    assert detect_tool(jtl(3)) == "jmeter"
    assert detect_tool(b'<?xml version="1.0"?>\n<testResults version="1.2"></testResults>') == "jmeter"
    assert detect_tool(GATLING, "simulation.log") == "gatling"
    assert detect_tool(LOCUST, "run_stats.csv") == "locust"
    with pytest.raises(ResultFileError, match="JMeter .jtl"):
        detect_tool(b"hello,world\n1,2\n")
    with pytest.raises(ResultFileError, match="binary format"):
        detect_tool(b"\x00\x01\x02binary", "simulation.log")


def test_jmeter_csv_gives_exact_totals_per_request_and_a_timeline():
    summary = summarize(read_jmeter_csv(jtl(100)))
    metrics, evidence = summary["metrics"], summary["perfagent_evidence"]
    assert metrics["http_reqs"]["count"] == 100
    assert metrics["http_req_failed"]["passes"] == 10 and metrics["http_req_failed"]["rate"] == 0.1
    assert metrics["http_req_duration"]["max"] == 109 and metrics["http_req_duration"]["min"] == 10
    assert metrics["vus"]["max"] == 5
    names = {e["name"]: e for e in evidence["per_endpoint"]}
    assert set(names) == {"GET /products", "POST /orders"}
    assert names["GET /products"]["failed"] == 10 and names["GET /products"]["status_codes"] == {"200": 40, "500": 10}
    assert names["GET /products"]["failure_example_ms"] == {"500": 10}
    assert evidence["samples"] and evidence["samples"][-1]["requests"] == 100
    assert evidence["sampled_percentiles"] is False


def test_jmeter_xml_reads_top_level_samples():
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n<testResults version="1.2">\n'
        b'<httpSample t="120" ts="1700000000000" s="true" lb="Home" rc="200" na="3">'
        b'<httpSample t="50" ts="1700000000000" s="true" lb="child" rc="200"/></httpSample>\n'
        b'<sample t="300" ts="1700000001000" s="false" lb="Checkout" rc="503" na="4"/>\n'
        b"</testResults>"
    )
    raw, tool = convert_result_file(xml, "results.jtl")
    data = json.loads(raw)
    assert tool == "jmeter"
    assert data["metrics"]["http_reqs"]["count"] == 2  # the child is part of its parent's time
    assert data["metrics"]["http_req_failed"]["passes"] == 1
    with pytest.raises(ResultFileError, match="DOCTYPE"):
        convert_result_file(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><testResults/>')


def test_gatling_log_reads_requests_failures_and_active_users():
    requests = read_gatling(GATLING)
    assert [r.label for r in requests] == ["List products", "List products", "Place order", "Place order"]
    assert [r.elapsed_ms for r in requests] == [40, 60, 200, 100]
    failed = next(r for r in requests if not r.ok)
    assert failed.code == "503"
    assert [r.users for r in sorted(requests, key=lambda r: r.start_ms)] == [1, 2, 2, 1]


def test_locust_stats_keep_locust_percentiles_and_have_no_timeline():
    raw, tool = convert_result_file(LOCUST, "run_stats.csv")
    data = json.loads(raw)
    assert tool == "locust"
    assert data["metrics"]["http_reqs"] == {"count": 1000, "rate": 33.3}
    assert data["metrics"]["http_req_duration"]["p(95)"] == 130
    assert data["perfagent_evidence"]["samples"] == []
    assert [e["name"] for e in data["perfagent_evidence"]["per_endpoint"]] == ["GET /products", "POST /orders"]
    with pytest.raises(ResultFileError, match="Aggregated"):
        convert_result_file(LOCUST.replace(b",Aggregated,", b",Total,"))


def test_whole_test_pass_rules_are_judged_and_scoped_rules_are_left_out():
    summary = summarize(read_jmeter_csv(jtl(100)))
    judged = apply_pass_rules(
        summary,
        [
            {"metric": "p95_ms", "op": "<", "value": 500},
            {"metric": "error_rate", "op": "<", "value": 0.05},
            {"metric": "p95_ms", "op": "<", "value": 1, "step": "Checkout"},
            {"metric": "checks_rate", "op": ">", "value": 0.9},
        ],
    )
    assert judged == 2
    assert summary["metrics"]["http_req_duration"]["thresholds"] == {"p(95)<500": {"ok": True}}
    assert summary["metrics"]["http_req_failed"]["thresholds"] == {"rate<0.05": {"ok": False}}


def test_empty_and_broken_files_explain_what_to_send():
    with pytest.raises(ResultFileError, match="no requests"):
        convert_result_file(JTL_HEADER.encode())
    with pytest.raises(ResultFileError, match="Row 2"):
        convert_result_file((JTL_HEADER + "abc,def,x,200,OK,t,true,1,1\n").encode())


FIELDS = {"target": "https://fixture.test", "environment": "qa", "release": "v8"}


def test_jmeter_result_becomes_a_report_only_test(setup):
    client, _, _, _, _ = setup
    project_id = project(client, "Commerce")["project_id"]
    response = client.post(
        f"/api/projects/{project_id}/imported-results",
        data=FIELDS,
        files={"file": ("results.jtl", jtl(200), "text/csv")},
    )
    assert response.status_code == 200, response.text
    run_id = response.json()["run_id"]
    report = client.get(f"/api/runs/{run_id}/saved-report").json()
    assert report["tool"] == "jmeter"
    assert report["execution"]["imported_tool"] == "JMeter"
    assert report["execution"]["test_name"] == "Imported JMeter result"
    assert report["execution"]["endpoint_summary"] == "2 request labels reported by JMeter"
    assert report["snapshot"]["requests"] == 200
    assert len(report["samples"]) > 1
    # The same file again is the same run.
    again = client.post(
        f"/api/projects/{project_id}/imported-results",
        data=FIELDS,
        files={"file": ("results.jtl", jtl(200), "text/csv")},
    )
    assert again.json()["reused"] is True
    html = client.get(f"/api/runs/{run_id}/report.html")
    if html.status_code == 200:
        assert "JMeter result imported" in html.text or "JMeter" in html.text


def test_locust_and_gatling_import_and_bad_files_are_refused(setup):
    client, _, _, _, _ = setup
    project_id = project(client, "Commerce")["project_id"]
    for name, body, tool in (("run_stats.csv", LOCUST, "locust"), ("simulation.log", GATLING, "gatling")):
        response = client.post(
            f"/api/projects/{project_id}/imported-results", data=FIELDS, files={"file": (name, body, "text/plain")}
        )
        assert response.status_code == 200, response.text
        report = client.get(f"/api/runs/{response.json()['run_id']}/saved-report").json()
        assert report["tool"] == tool
    bad = client.post(
        f"/api/projects/{project_id}/imported-results",
        data=FIELDS,
        files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert bad.status_code == 422 and "JMeter" in bad.json()["detail"]


def test_jmeter_result_attached_to_a_test_is_judged_by_its_pass_rules(setup):
    client, engine, _, _, _ = setup
    project_id = project(client, "Commerce")["project_id"]
    assert client.put("/api/plans/plan/project", json={"project_id": project_id}).status_code == 200
    with Session(engine) as session:
        plan = session.get(PlanRow, "plan")
        model = json.loads(plan.load_model_json)
        model["thresholds"] = [
            {"metric": "p95_ms", "op": "<", "value": 50},
            {"metric": "error_rate", "op": "<", "value": 0.5},
        ]
        plan.load_model_json = json.dumps(model)
        session.commit()
    response = client.post(
        f"/api/projects/{project_id}/ci-results",
        data={**FIELDS, "plan_id": "plan"},
        files={"file": ("results.jtl", jtl(100), "text/csv")},
    )
    assert response.status_code == 200, response.text
    report = client.get(f"/api/runs/{response.json()['run_id']}/saved-report").json()
    assert report["tool"] == "jmeter"
    outcomes = {(c["op"], c["target"]): c["passed"] for c in report["verdict"]["checks"]}
    assert outcomes[("<", 50.0)] is False and outcomes[("<", 0.5)] is True
    assert report["verdict"]["overall_passed"] is False


def test_jmeter_xml_with_a_utf16_doctype_is_refused():
    # A byte search for "<!DOCTYPE" misses UTF-16; the parser must refuse it anyway.
    from perfagent.importers.results import read_jmeter_xml

    doc = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE x [<!ENTITY a "b">]><testResults/>'
    with pytest.raises(ResultFileError, match="DOCTYPE"):
        read_jmeter_xml(doc.encode("utf-16"))

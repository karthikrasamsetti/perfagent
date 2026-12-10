"""R2 part B: file uploads, raw/XML bodies, and cURL and JMeter imports.

The real-k6 proof that uploads and XML reach a server is in
tests/test_practice_api_acceptance.py (test_receipt_files_and_xml_are_sent_to_the_practice_shop).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from perfagent.contracts.load_model import LoadModel, Step
from perfagent.generator.gatling_renderer import render_gatling
from perfagent.generator.jmeter_renderer import render_jmeter
from perfagent.generator.k6_renderer import render_k6
from perfagent.generator.locust_renderer import render_locust
from perfagent.importers import ImportError_, detect_format, import_endpoints
from perfagent.importers.curl import split_commands, tokenize
from perfagent.planner.planner import draft_plan_without_ai
from perfagent.planner.spec import EndpointSpec, PlanRequest
from tests.test_api import client  # noqa: F401  (isolated SQLite app fixture)

FIXTURE = Path(__file__).parent / "fixtures" / "practice_shop.jmx"
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="


def _model(*steps: dict, headers: dict | None = None) -> LoadModel:
    return LoadModel.model_validate(
        {
            "target_base_url": "https://shop.test",
            "headers": headers or {},
            "scenarios": [{"name": "journey", "steps": list(steps)}],
            "load_profile": {"stages": [{"duration_seconds": 10, "target_users": 1}]},
        }
    )


UPLOAD = {
    "name": "upload",
    "method": "POST",
    "path": "/receipts",
    "body_format": "multipart",
    "body": {"note": "paid ${uuid}", "count": 2},
    "files": [
        {"field": "file", "filename": "r.png", "content_type": "image/png", "content": PNG, "encoding": "base64"},
        {
            "field": "memo",
            "filename": "memo.txt",
            "content_type": "text/plain",
            "content": "hello ${not_a_placeholder}",
        },
    ],
}
QUOTE = {
    "name": "quote",
    "method": "POST",
    "path": "/quote",
    "body_format": "raw",
    "content_type": "application/xml",
    "raw_body": '<quote id="${uuid}"><note>`back` ticks and ${"{"}braces}</note></quote>',
    "assertions": [{"kind": "body_contains", "value": "<price>"}],
}


# ---------------------------------------------------------------- plan contract
def test_new_body_fields_are_left_out_of_saved_plans_when_unused():
    step = Step(name="a", method="POST", path="/a", body={"x": 1})
    assert set(step.model_dump()) == {"name", "method", "path", "body", "extract", "assertions", "graphql_query"}
    upload = Step.model_validate(UPLOAD).model_dump()
    assert upload["files"][1] == {
        "field": "memo",
        "filename": "memo.txt",
        "content_type": "text/plain",
        "content": "hello ${not_a_placeholder}",
    }  # text encoding is the default
    assert "raw_body" not in upload and "content_type" not in upload


@pytest.mark.parametrize(
    ("step", "message"),
    [
        ({"files": [{"content": "x"}]}, "only be sent with a multipart"),
        ({"raw_body": "<a/>"}, "only used with a raw"),
        ({"body_format": "raw", "content_type": "text/xml\r\nX-Evil: 1"}, "line breaks"),
        ({"body_format": "multipart", "body": {"a": {"b": 1}}}, "simple values"),
        ({"body_format": "multipart", "files": [{"content": "!!!", "encoding": "base64"}]}, "not valid base64"),
        ({"body_format": "multipart", "files": [{"content": "x" * (256 * 1024 + 1)}]}, "larger than 256 KB"),
        ({"body_format": "multipart", "files": [{"filename": 'a".png', "content": "x"}]}, "quotes or line breaks"),
        ({"body_format": "raw", "graphql_query": "query { a }"}, "GraphQL"),
    ],
)
def test_body_fields_are_checked(step, message):
    with pytest.raises(ValidationError, match=message):
        Step.model_validate({"name": "a", "method": "POST", "path": "/a", **step})


# ---------------------------------------------------------------- k6 script
def test_k6_sends_files_with_http_file_and_no_fixed_content_type():
    script = render_k6(_model(UPLOAD, headers={"Content-Type": "application/json", "X-Trace": "1"}))
    assert "import perfagentEncoding from 'k6/encoding';" in script
    assert (
        'perfagentMultipart({"note": `paid ${crypto.randomUUID()}`, "count": 2}, '
        f'[["file", http.file(perfagentFileData("{PNG}", "base64"), "r.png", "image/png")], '
        '["memo", http.file(perfagentFileData("hello ${not_a_placeholder}", "text"), "memo.txt", "text/plain")]])'
    ) in script
    # k6 writes the multipart boundary; a test-wide JSON Content-Type is dropped for this step.
    assert "const params = { headers: perfagentNoContentType(Object.assign({}, HEADERS))" in script


def test_k6_sends_raw_xml_as_written_with_its_content_type():
    script = render_k6(_model(QUOTE))
    assert (
        'const payload = `<quote id=\\"${crypto.randomUUID()}\\"><note>\\`back\\` ticks and '
        '\\${\\"{\\"}braces}</note></quote>`;'
    ) in script
    assert "{ headers: { 'Content-Type': \"application/xml\" }" in script
    assert "body contains <price>" in script
    assert "perfagentMultipart" not in script and "k6/encoding" not in script


def test_raw_body_defaults_to_plain_text():
    script = render_k6(_model({"name": "t", "method": "PUT", "path": "/t", "body_format": "raw", "raw_body": "hi"}))
    assert "'Content-Type': \"text/plain\"" in script


def test_other_tools_send_raw_bodies_and_locust_sends_files():
    model = _model(UPLOAD, QUOTE)
    locust = render_locust(model)
    assert "import base64" in locust and "'body_format': 'multipart'" in locust
    compile(locust, "locustfile.py", "exec")
    assert "&lt;quote id=" in render_jmeter(model)
    gatling = render_gatling(model)
    assert '.header("Content-Type", "application/xml")' in gatling and 'StringBody("<quote id=' in gatling


# ---------------------------------------------------------------- cURL import
DEVTOOLS = r"""
# Copied from the browser
curl 'https://shop.test/api/login' \
  -H 'accept: application/json' \
  -H 'content-type: application/json' \
  -H 'sec-ch-ua: "Chromium";v="131"' \
  -H 'cookie: sid=s3cr3t; theme=dark' \
  -H 'user-agent: Mozilla/5.0' \
  --data-raw '{"email":"ada@example.com","password":"Practice-123"}' \
  --compressed
curl "https://shop.test/api/products?page=2&size=10" -H "Authorization: Bearer eyJabc.def.ghi" -sSL && \
curl -X POST https://shop.test/api/orders/42/receipt -F 'file=@/Users/me/receipt.png;type=image/png' -F note=paid -u ada:pw
curl https://shop.test/api/quote -H 'Content-Type: application/xml' --data-binary $'<quote>\n  <postcode>560001</postcode>\n</quote>'
curl -G https://shop.test/api/search -d q=shoes --data-urlencode 'name=red shoes'
curl https://shop.test/api/form -d 'user=ada&pass=x'
curl --json '{"a":[1,2]}' https://shop.test/api/json
echo done
"""


def _curl() -> dict:
    return import_endpoints("paste.txt", DEVTOOLS).to_dict()


def test_curl_commands_become_requests():
    result = _curl()
    assert result["source"] == "curl" and result["base_url"] == "https://shop.test"
    login, products, receipt, quote, search, form, json_step = result["endpoints"]
    assert (login["method"], login["path"]) == ("POST", "/api/login")
    assert login["example_body"] == {"email": "ada@example.com", "password": "Practice-123"}
    assert "body_format" not in login  # JSON is the default
    # Browser noise and the body's Content-Type are left out; ordinary headers are kept.
    assert login["headers"] == {"accept": "application/json", "user-agent": "Mozilla/5.0"}
    assert products["method"] == "GET" and products["query_params"] == {"page": "2", "size": "10"}
    assert receipt["body_format"] == "multipart" and receipt["example_body"] == {"note": "paid"}
    assert receipt["files"][0] | {"content": ""} == {
        "field": "file",
        "filename": "receipt.png",
        "content_type": "image/png",
        "content": "",
        "encoding": "base64",
    }
    assert quote["body_format"] == "raw" and quote["content_type"] == "application/xml"
    assert quote["raw_body"] == "<quote>\n  <postcode>560001</postcode>\n</quote>"
    assert search["method"] == "GET" and search["query_params"] == {"q": "shoes", "name": "red shoes"}
    assert form["method"] == "POST" and form["body_format"] == "form"
    assert form["example_body"] == {"user": "ada", "pass": "x"}
    assert json_step["example_body"] == {"a": [1, 2]} and json_step["headers"] == {"Accept": "application/json"}
    assert any("not curl commands" in w for w in result["warnings"])
    assert any("receipt.png" in w and "sample file" in w for w in result["warnings"])


def test_curl_sign_in_values_are_kept_but_shown_masked():
    login, products, receipt, *_ = _curl()["endpoints"]
    assert login["secret_headers"] == {"cookie": "sid=s3cr3t; theme=dark"}
    assert login["secret_headers_shown"] == {"cookie": "•••"}
    assert products["secret_headers_shown"] == {"Authorization": "Bearer •••"}
    assert receipt["secret_headers"] == {"Authorization": "Basic " + base64.b64encode(b"ada:pw").decode()}
    shown = json.dumps({k: v for k, v in login.items() if k != "secret_headers"})
    assert "s3cr3t" not in shown
    # Sent like any other header when a plan is drafted from the import.
    spec = EndpointSpec.model_validate(products)
    assert spec.headers == {"Authorization": "Bearer eyJabc.def.ghi"}


def test_shell_quoting_follows_bash():
    assert tokenize("""curl 'a b' "c \\"d\\" $e" $'f\\tg\\x41\\u00e9' h\\ i""") == [
        "curl",
        "a b",
        'c "d" $e',
        "f\tgAé",
        "h i",
    ]
    commands, skipped = split_commands("curl a; curl b | jq . \n$ curl c\nls -la")
    assert commands == [["a"], ["b"], ["c"]] and skipped == 2
    assert split_commands("curl http://x/?a=1&b=2")[0] == [["http://x/?a=1&b=2"]]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("curl 'unclosed", "not closed"),
        ("curl -X TRACE http://x/", "could be imported"),
        ("curl -s", "could be imported"),
    ],
)
def test_curl_errors_are_plain(text, message):
    with pytest.raises(ImportError_, match=message):
        import_endpoints("paste.curl", text)


def test_curl_method_and_short_options():
    endpoints = import_endpoints(
        "p.curl", "curl -XPUT -H'X-Mode: fast' -d'{\"a\":1}' shop.test/items/1\ncurl -I http://shop.test/health"
    ).to_dict()["endpoints"]
    assert endpoints[0]["method"] == "PUT" and endpoints[0]["headers"] == {"X-Mode": "fast"}
    assert endpoints[0]["example_body"] == {"a": 1} and endpoints[1]["method"] == "HEAD"


# ---------------------------------------------------------------- JMeter import
def test_jmeter_plan_becomes_requests_and_a_suggested_load():
    assert detect_format("plan.jmx", FIXTURE.read_text()) == "jmeter"
    result = import_endpoints("plan.jmx", FIXTURE.read_text()).to_dict()
    assert result["source"] == "jmeter" and result["base_url"] == "http://127.0.0.1:8010"
    assert result["suggested_load"] == {"name": "Shoppers", "users": 25, "ramp_up_seconds": 30, "duration_seconds": 300}
    assert result["data_files"] == [{"filename": "users.csv", "columns": ["email", "password"]}]
    names = [e["description"] for e in result["endpoints"]]
    assert names == ["sign in", "list products", "shipping quote", "upload receipt"]  # disabled one skipped
    login, products, quote, upload = result["endpoints"]
    assert login["example_body"] == {"email": "${email}", "password": "${password}"}
    assert login["extract"] == [{"var": "token", "source": "json", "path": "access_token"}]
    assert login["assertions"] == [{"kind": "status", "op": "eq", "value": "200"}]
    assert login["headers"] == {"Accept": "application/json"}  # plan-wide header manager
    assert products["query_params"] == {"page": "${randomInt(1,3)}"}
    assert products["extract"] == [{"var": "product_id", "source": "regex", "path": '"id":\\s*(\\d+)'}]
    assert quote["body_format"] == "raw" and quote["content_type"] == "application/xml"
    assert quote["raw_body"].startswith("<quote><postcode>560001")
    # A captured token stays a placeholder (the test-plan variable's empty default is not used).
    assert quote["headers"]["Authorization"] == "Bearer ${token}"
    assert quote["assertions"] == [{"kind": "body_contains", "op": "eq", "value": "<price>"}]
    assert upload["body_format"] == "multipart" and upload["example_body"] == {"note": "paid ${uuid}"}
    assert upload["files"][0]["filename"] == "receipt.png" and upload["files"][0]["encoding"] == "base64"
    assert upload["path"] == "/orders/${order_id}/receipt"
    warnings = " ".join(result["warnings"])
    assert "users.csv" in warnings and "JSR223Sampler" in warnings and "sample files" in warnings


def test_imported_requests_keep_their_bodies_and_captures_in_the_plan():
    result = import_endpoints("plan.jmx", FIXTURE.read_text()).to_dict()
    request = PlanRequest(
        target_base_url=result["base_url"], max_users=2, duration_seconds=30, endpoints=result["endpoints"]
    )
    model = draft_plan_without_ai(request).load_model
    steps = {step.name: step for step in model.scenarios[0].steps}
    assert steps["sign in"].extract[0].var == "token"
    assert steps["shipping quote"].body_format == "raw"
    assert steps["shipping quote"].content_type == "application/xml"
    assert steps["upload receipt"].body_format == "multipart" and steps["upload receipt"].files
    script = render_k6(LoadModel.model_validate(model.model_dump()))
    assert "http.file(" in script and 'vars.token = res.json("access_token")' in script


@pytest.mark.parametrize(
    "content",
    [
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><jmeterTestPlan><hashTree/></jmeterTestPlan>',
        '<!DOCTYPE x SYSTEM "file:///etc/passwd"><jmeterTestPlan/>',
    ],
)
def test_jmeter_plans_with_entities_are_refused(content):
    with pytest.raises(ImportError_):
        import_endpoints("evil.jmx", content)


def test_jmeter_errors_are_plain():
    with pytest.raises(ImportError_, match="not valid XML"):
        import_endpoints("bad.jmx", "<jmeterTestPlan><hashTree>")
    with pytest.raises(ImportError_, match="No HTTP requests"):
        import_endpoints("empty.jmx", "<jmeterTestPlan><hashTree><TestPlan/><hashTree/></hashTree></jmeterTestPlan>")


# ---------------------------------------------------------------- API
def test_import_route_takes_jmx_files_and_pasted_curl(client):  # noqa: F811
    jmx = client.post("/api/import-endpoints", files={"file": ("shop.jmx", FIXTURE.read_text(), "application/xml")})
    assert jmx.status_code == 200, jmx.text
    assert jmx.json()["suggested_load"]["users"] == 25
    pasted = client.post("/api/import-endpoints", files={"file": ("commands.curl", DEVTOOLS, "text/plain")})
    assert pasted.status_code == 200, pasted.text
    assert len(pasted.json()["endpoints"]) == 7
    unknown = client.post("/api/import-endpoints", files={"file": ("notes.txt", "hello", "text/plain")})
    assert unknown.status_code == 400 and "curl commands" in unknown.json()["detail"]


def test_curl_never_replays_another_origins_credentials_on_the_first_target():
    result = import_endpoints(
        "commands.curl",
        "\n".join(
            [
                "curl https://shop.test/products",
                "curl -H 'Authorization: Bearer second-origin-secret' https://other.test/cart",
            ]
        ),
    ).to_dict()
    assert result["base_url"] == "https://shop.test"
    assert [step["path"] for step in result["endpoints"]] == ["/products"]
    assert "different origin" in result["warnings"][0]
    assert "second-origin-secret" not in json.dumps(result)


def test_request_preview_shows_xml_and_file_metadata_without_bytes():
    from perfagent.request_data import preview_requests

    model = _model({**QUOTE, "raw_body": "<quote>${missing}</quote>"}, UPLOAD)
    raw, upload = preview_requests(model)["steps"]
    assert raw["content_type"] == "application/xml"
    assert raw["requests"][0]["body"] == "<quote>${missing}</quote>"
    assert raw["undefined"] == ["missing"]
    assert upload["files"][0] == {"field": "file", "filename": "r.png", "content_type": "image/png"}
    assert PNG not in json.dumps(upload)


def test_refinement_prompt_omits_raw_body_and_files_and_restores_them():
    from perfagent.planner.refine import apply_refine_controls, build_refine_prompt

    base = _model(QUOTE, UPLOAD)
    prompt = build_refine_prompt(base, "Increase the arrival rate")
    assert PNG not in prompt and "<quote id" not in prompt
    proposed = _model({**QUOTE, "raw_body": ""}, {**UPLOAD, "files": []})
    refined, _ = apply_refine_controls(base, proposed)
    assert refined.scenarios[0].steps[0].raw_body == QUOTE["raw_body"]
    assert refined.scenarios[0].steps[1].files[0].content == PNG


def test_raw_text_can_be_the_only_consumer_of_the_data_file():
    from perfagent.planner.review import review_plan

    model = _model({**QUOTE, "raw_body": "<quote postcode='${postcode}' city='${randomCity}' />"})
    assert any(f.code == "unresolved_value" and "postcode" in f.message for f in review_plan(model))
    model = LoadModel.model_validate(
        model.model_dump()
        | {
            "data_file": {
                "filename": "addresses.csv",
                "fields": ["postcode"],
                "row_count": 1,
            }
        }
    )
    assert not any(f.code == "unresolved_value" for f in review_plan(model))
    script = render_k6(model)
    assert "addresses.csv" in script and "row.postcode" in script and "function fakeCity()" in script

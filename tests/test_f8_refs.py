"""F8 batch B2: ${secret:NAME} references - syntax and places, rendering, export, the non-k6
refusal, AI redaction and references the AI invents."""

from __future__ import annotations

import copy
import glob
import hashlib
import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from perfagent.api.run_inputs import script_workload_version
from perfagent.contracts.load_model import LoadModel, fill_source, header_env_names
from perfagent.contracts.secret_refs import (
    INVENTED_MESSAGE,
    InventedSecret,
    SecretsNeedK6,
    check_not_invented,
    env_name,
    mentioned_names,
    refs_in,
    request_refs,
    whole_reference,
)
from perfagent.generator import render, supported_tools
from perfagent.gitexport.framework import (
    ExportError,
    build_framework,
    hidden_value_names,
    is_secret_header,
    literal_secret_warnings,
    render_export_script,
)
from perfagent.guardrails.redaction import redact, redact_text, remove_credentials, remove_secrets
from tests.test_api import client  # noqa: F401  (isolated SQLite API client fixture)

ROOT = Path(__file__).resolve().parents[1]
PROFILE = {"stages": [{"duration_seconds": 30, "target_users": 5}]}


def _plan(**extra) -> dict:
    base = {
        "target_base_url": "https://shop.example.test",
        "scenarios": [
            {
                "name": "Buy",
                "steps": [
                    {"name": "Home", "path": "/home"},
                    {"name": "Order", "method": "POST", "path": "/orders", "body": {"sku": "A1"}},
                ],
            }
        ],
        "load_profile": PROFILE,
    }
    base.update(extra)
    return base


def _model(**extra) -> LoadModel:
    return LoadModel.model_validate(_plan(**extra))


def _with_step(**fields) -> dict:
    plan = _plan()
    plan["scenarios"][0]["steps"][1].update(fields)
    return plan


# ------------------------------------------------------------------------------ syntax


def test_secret_is_the_same_value_as_env_perf_fill():
    assert env_name("API_KEY") == "PERF_FILL_API_KEY"
    assert whole_reference("${secret:API_KEY}") == "PERF_FILL_API_KEY"
    assert whole_reference("${env:PERF_FILL_API_KEY}") == "PERF_FILL_API_KEY"
    assert whole_reference("Bearer ${secret:API_KEY}") is None
    assert fill_source("${secret:PASSWORD}") == ("env", "PERF_FILL_PASSWORD")
    assert whole_reference("${secret:" + "A" * 40 + "}") == "PERF_FILL_" + "A" * 40


@pytest.mark.parametrize(
    "name", ["api_key", "1KEY", "_KEY", "A" * 41, "API-KEY", "API KEY", ""], ids=lambda n: n[:12] or "empty"
)
def test_badly_formed_names_are_refused_without_echoing_them(name):
    with pytest.raises(ValidationError) as caught:
        _model(headers={"X-Api-Key": "${secret:" + name + "}"})
    message = caught.value.errors()[0]["msg"]
    assert "capital letters, digits and _" in message
    assert "Header 'X-Api-Key'" in message
    assert "${secret:" + name + "}" not in message


def test_allowed_places_validate_and_are_listed():
    plan = _plan(
        headers={"X-Api-Key": "${secret:API_KEY}", "Authorization": "Bearer ${secret:TOKEN}"},
        auth={
            "kind": "client_credentials",
            "token_url": "/oauth/token",
            "client_id": "c",
            "client_secret": "${secret:CS}",
        },
    )
    step = plan["scenarios"][0]["steps"][1]
    step["headers"] = {"X-Sig": "v1=${secret:SIG}"}
    step["body"] = {"card": {"pan": "${secret:PAN}"}, "list": ["${secret:LISTED}"], "note": "k ${secret:INNER}"}
    plan["scenarios"][0]["steps"].append(
        {"name": "Raw", "method": "POST", "path": "/raw", "body_format": "raw", "raw_body": "<k>${secret:RAW}</k>"}
    )
    model = LoadModel.model_validate(plan)
    expected = {f"PERF_FILL_{n}" for n in ("API_KEY", "TOKEN", "CS", "SIG", "PAN", "LISTED", "INNER", "RAW")}
    assert refs_in(model) == expected == request_refs(model)
    assert expected <= header_env_names(model)


def test_sign_in_and_fill_values_accept_secret_references():
    model = _model(
        auth={
            "kind": "sign_in",
            "url": "/auth/login",
            "fields": {"username": "${email}", "password": "${secret:PASSWORD}"},
            "mfa": {"url": "/auth/mfa", "seed": "${secret:TOTP_SEED}"},
        },
        data_file={"filename": "users.csv", "fields": ["email"], "row_count": 3},
        browser={
            "journeys": [
                {
                    "name": "Sign in",
                    "steps": [
                        {"kind": "goto", "path": "/login"},
                        {"kind": "fill", "selector": "#password", "value": "${secret:WEB_PASSWORD}"},
                    ],
                }
            ]
        },
    )
    assert refs_in(model) == {"PERF_FILL_PASSWORD", "PERF_FILL_TOTP_SEED", "PERF_FILL_WEB_PASSWORD"}
    assert request_refs(model) == set()
    assert {"PERF_FILL_PASSWORD", "PERF_FILL_TOTP_SEED"} <= model.auth.env_names()
    script = render(model)[1]
    assert "PERF_FILL_PASSWORD" in script and "${secret:" not in script


REFUSED = [
    ("target address", lambda: _plan(target_base_url="https://${secret:HOST}.example.test"), "target address"),
    ("step path", lambda: _with_step(path="/orders/${secret:ID}"), "step 'Order', the path"),
    ("query parameter", lambda: _with_step(query_params={"key": "${secret:API_KEY}"}), "query parameter 'key'"),
    (
        "check",
        lambda: _with_step(assertions=[{"kind": "body_contains", "op": "contains", "value": "${secret:X}"}]),
        "step 'Order', a check",
    ),
    ("extract", lambda: _with_step(extract=[{"var": "v", "path": "${secret:X}"}]), "step 'Order', a saved value"),
    ("step name", lambda: _with_step(name="Order ${secret:X}"), "the step name"),
    ("graphql", lambda: _with_step(graphql_query='query { a(k: "${secret:X}") }'), "GraphQL query"),
    ("content type", lambda: _with_step(body_format="raw", raw_body="x", content_type="${secret:X}"), "content type"),
    ("body key", lambda: _with_step(body={"${secret:X}": "v"}), "cannot use a secret"),
    ("header name", lambda: _plan(headers={"${secret:X}": "v"}), "cannot use a secret"),
    ("test name", lambda: _plan(test_name="Shop ${secret:X}"), "the test name"),
    ("environment", lambda: _plan(environment="${secret:X}"), "environment"),
    (
        "token URL",
        lambda: _plan(
            auth={"kind": "client_credentials", "token_url": "/t?k=${secret:X}", "client_id": "c", "client_secret": "s"}
        ),
        "token URL",
    ),
    (
        "client id",
        lambda: _plan(
            auth={"kind": "client_credentials", "token_url": "/t", "client_id": "${secret:X}", "client_secret": "s"}
        ),
        "auth.client_id",
    ),
    (
        "client secret inside text",
        lambda: _plan(
            auth={"kind": "client_credentials", "token_url": "/t", "client_id": "c", "client_secret": "x${secret:CS}"}
        ),
        "must be the secret alone",
    ),
    (
        "sign-in URL",
        lambda: _plan(auth={"kind": "sign_in", "url": "/login/${secret:X}", "fields": {"user": "a"}}),
        "sign-in URL",
    ),
    (
        "refresh URL",
        lambda: _plan(
            auth={"kind": "sign_in", "url": "/login", "refresh_url": "/r/${secret:X}", "fields": {"user": "a"}}
        ),
        "refresh URL",
    ),
    (
        "MFA URL",
        lambda: _plan(
            auth={
                "kind": "sign_in",
                "url": "/login",
                "fields": {"user": "a"},
                "mfa": {"url": "/mfa/${secret:X}", "seed": "${secret:SEED}"},
            }
        ),
        "MFA URL",
    ),
    (
        "sign-in field inside text",
        lambda: _plan(auth={"kind": "sign_in", "url": "/login", "fields": {"user": "u-${secret:X}"}}),
        "must be the secret alone",
    ),
    (
        "threshold",
        lambda: _plan(thresholds=[{"metric": "p95_ms", "op": "<", "value": 500, "step": "${secret:X}"}]),
        "pass rule",
    ),
    (
        "data generator pattern",
        lambda: _plan(
            data_file={
                "filename": "made.csv",
                "fields": ["code"],
                "row_count": 5,
                "generator": {"rows": 5, "columns": [{"name": "code", "kind": "pattern", "pattern": "${secret:X}"}]},
            }
        ),
        "Column 'code'",
    ),
    (
        "browser goto path",
        lambda: _plan(browser={"pages": [{"name": "Shop", "path": "/shop/${secret:X}"}]}),
        "browser.pages[0].path cannot use a secret",
    ),
    (
        "browser journey goto",
        lambda: _plan(browser={"journeys": [{"name": "J", "steps": [{"kind": "goto", "path": "/a/${secret:X}"}]}]}),
        "browser.journeys[0].steps[0].path cannot use a secret",
    ),
    (
        "browser expected text",
        lambda: _plan(
            browser={
                "journeys": [
                    {
                        "name": "J",
                        "steps": [
                            {"kind": "goto", "path": "/a"},
                            {"kind": "expect_text", "selector": "h1", "text": "${secret:X}"},
                        ],
                    }
                ]
            }
        ),
        "browser.journeys[0].steps[1].text cannot use a secret",
    ),
]


@pytest.mark.parametrize("plan, field", [(p, f) for _, p, f in REFUSED], ids=[r[0] for r in REFUSED])
def test_every_refused_place_is_refused_with_a_plain_error(plan, field):
    with pytest.raises(ValidationError) as caught:
        LoadModel.model_validate(plan())
    messages = " ".join(error["msg"] for error in caught.value.errors())
    assert field.lower() in messages.lower(), messages


def test_env_spelling_outside_the_allowed_places_still_loads():
    """Plans saved before F8 may hold ${env:...} anywhere; they keep loading and rendering."""
    model = LoadModel.model_validate(_with_step(path="/a/${env:PERF_FILL_X}", query_params={"k": "${env:PERF_FILL_Y}"}))
    assert request_refs(model) == set()
    script = render(model)[1]
    assert "\\${env:PERF_FILL_X}" in script and "__ENV.PERF_FILL_Y" not in script


# --------------------------------------------------------------------- golden renders

# Hashes recorded with the code before F8 (commit 839a23b). Plans without references must
# render byte for byte the same, so their workload_version does not change.
FIXTURE_GOLDEN = {
    "sample_project/plan.json": ["e87c238563332a18", "433c9cee54069ece", "refused", "refused", "refused"],
    "evaluation/verify_cases/01-missing-body-field.json": [
        "47a27b51771f2f7e", "aad10f729e477698", "bf4f2a825946103c", "904e36f42c0f1163", "52bcdc7296ec441c"],
    "evaluation/verify_cases/02-token-saved-from-wrong-field.json": [
        "cd11d90f314230a1", "5c85ab0f0846c536", "96229d95104303f4", "37c1bf4617a0c9ca", "dc0a2d4d6c68f47a"],
    "evaluation/verify_cases/03-data-user-locked.json": [
        "eea4747b7ca31d86", "72320d70dca13ef9", "20e1be4faea9ce89", "1a0b0e2b9f591a4c", "a35f31f2cdc46191"],
    "evaluation/verify_cases/04-connection-refused.json": [
        "475b1cdcef75bd45", "084a0a5c99114667", "ce812f20156346d7", "10d3e8adddddb8d9", "514e7fafca5bce31"],
    "evaluation/verify_cases/05-server-error.json": [
        "b583d90dee3be2cf", "1b8422c9515bc090", "4a45eda957966615", "7ab956d8fb27d04b", "2d1dc949519b6904"],
    "evaluation/verify_cases/06-path-typo.json": [
        "28433d06a57a400b", "4ac95698949cae1a", "c8499e30178beee7", "78ae5aa9821397ca", "9fe0c5a4687a569d"],
    "evaluation/verify_cases/07-rate-limited-machine.json": [
        "7380d10c8a2c6104", "13795912bed22299", "8eecec716c0cb755", "c18279b34ae825c3", "698f61ef0e9f7fa1"],
    "evaluation/verify_cases/08-smoke-slow-but-correct.json": [
        "f9c8cd1b61ee1a4b", "d32a8eb6336a4ea1", "ce812f20156346d7", "10d3e8adddddb8d9", "867ae79e47cfa2cf"],
    "evaluation/verify_cases/09-order-id-from-data-gone.json": [
        "e987959b5563b16c", "5ac6296607bfbafd", "4cb0c5d801f1a49d", "680aef8310bf544f", "3e8a3901ff8f4da8"],
    "evaluation/verify_cases/10-200-with-error-body.json": [
        "40f803a6a804a6d2", "f4d2adecdf68fa24", "bc5ebb10b46e3553", "89ca0b3ca6037669", "dfe685f67642b465"],
    "evaluation/verify_cases/11-html-sign-in-page.json": [
        "f67c1f0ce2715c82", "ef05aee8ec8d7708", "0ec48240e160b984", "fac7283274224a30", "076677c1878540ce"],
    "evaluation/verify_cases/12-capture-wrong-field-fails-later.json": [
        "286fcaf791eef377", "32a5b757aa2cac09", "7a0b4ad22f05cbfe", "e90b540a7aa3b3b2", "8cbf15fddb0f21b2"],
    "evaluation/verify_cases/13-check-expects-200-site-says-201.json": [
        "8f846d3ea26c65f9", "79ba95e43a4cd084", "6ed1bd5e1b10a024", "0c876481767f0ef4", "76be82c18825a907"],
    "evaluation/verify_cases/14-value-the-test-does-not-have.json": [
        "948d84bd21a16592", "116cdbaff132b06a", "1d01530cc52a289c", "313d67324ac5d2f2", "89466c7585ea6fde"],
    "evaluation/verify_cases/15-timeout-after-deploy.json": [
        "de446ac50b62f5b2", "215efe27f3728d40", "99de41189bd4a3b4", "bb572fde808fc0f8", "b63d2502eff7e3d5"],
    "tests/qa/area-d/data/planA.json": [
        "c25775b7c76c6eb3", "c5b69818627c400d", "2c46cda8d3c20635", "f38d98f616dc41d4", "5c98f5ae10a5d0da"],
    "tests/qa/area-d/data/planB.json": [
        "4328afed125c7414", "22c3c143b206072e", "2c46cda8d3c20635", "f38d98f616dc41d4", "b053ab762d6c1683"],
}  # fmt: skip
TOOLS = ["k6", "gatling", "jmeter", "locust"]


def _short(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _fixture_plans() -> dict[str, dict]:
    src = ROOT / "src" / "perfagent"
    plans = {"sample_project/plan.json": json.loads((src / "sample_project" / "plan.json").read_text())}
    for path in sorted(glob.glob(str(src / "evaluation" / "verify_cases" / "*.json"))):
        plans[str(Path(path).relative_to(src))] = json.loads(Path(path).read_text())["plan"]
    for path in sorted(glob.glob(str(ROOT / "tests" / "qa" / "area-d" / "data" / "plan*.json"))):
        plans[str(Path(path).relative_to(ROOT))] = json.loads(Path(path).read_text())
    return {name: raw.get("load_model", raw) for name, raw in plans.items()}


def _hashes(model: LoadModel) -> list[str]:
    row = [_short(model.model_dump_json())]
    for tool in TOOLS:
        try:
            row.append(_short(render(model, tool)[1]))
        except ValueError:
            row.append("refused")
    return row


def test_fixture_plans_render_byte_for_byte_as_before():
    assert supported_tools() == TOOLS
    plans = _fixture_plans()
    assert set(plans) == set(FIXTURE_GOLDEN)
    for name, raw in plans.items():
        model = LoadModel.model_validate(raw)
        assert refs_in(model) == set(), name
        assert _hashes(model) == FIXTURE_GOLDEN[name], name


INLINE_PLANS = {
    "headers_oauth_bodies": {
        "target_base_url": "https://shop.example.test",
        "headers": {"X-Bot": "${env:PERF_FILL_BOT}", "Accept": "application/json", "X-Cost": "$5 {not} ${x"},
        "auth": {
            "kind": "client_credentials",
            "token_url": "/oauth/token",
            "client_id": "perf",
            "client_secret": "plain-secret-value",
        },
        "scenarios": [
            {
                "name": "Buy",
                "steps": [
                    {
                        "name": "Login",
                        "method": "POST",
                        "path": "/login",
                        "body": {"user": "${email}", "note": "costs $5 and ${env:LITERAL}", "n": 3},
                        "extract": [{"var": "sid", "path": "session.id"}],
                    },
                    {
                        "name": "Order",
                        "method": "POST",
                        "path": "/orders/${sid}",
                        "headers": {"X-Session": "S ${sid}", "X-Plain": "literal ${ text"},
                        "body_format": "raw",
                        "raw_body": "<order id='${sid}'>${uuid} costs $5 ${env:NOT_FILL}</order>",
                        "content_type": "application/xml",
                    },
                    {
                        "name": "Form",
                        "method": "POST",
                        "path": "/form",
                        "body_format": "form",
                        "body": {"a": "1", "b": "${randomInt(1,5)}"},
                        "query_params": {"q": "${sid}", "k": "v"},
                    },
                    {
                        "name": "Graph",
                        "method": "POST",
                        "path": "/graphql",
                        "graphql_query": "query { me { id } }",
                        "body": {"id": "${sid}"},
                    },
                ],
            }
        ],
        "data_file": {"filename": "users.csv", "fields": ["email"], "row_count": 3},
        "load_profile": PROFILE,
    },
    "sign_in_bypass_browser": {
        "target_base_url": "https://app.example.test",
        "headers": {"Authorization": "Bearer ${token}"},
        "auth": {
            "kind": "sign_in",
            "url": "/auth/login",
            "fields": {"username": "${email}", "password": "${env:PERF_FILL_PASSWORD}"},
            "mfa": {"url": "/auth/mfa", "seed": "${env:PERF_FILL_TOTP_SEED}"},
        },
        "access": {"bypass_header": {"name": "X-Load-Test", "env": "PERF_FILL_BOT_BYPASS"}},
        "browser": {
            "journeys": [
                {
                    "name": "Sign in",
                    "steps": [
                        {"kind": "goto", "path": "/login"},
                        {"kind": "fill", "selector": "#password", "value": "${env:PERF_FILL_PASSWORD}"},
                        {"kind": "fill", "selector": "#email", "value": "${email}"},
                    ],
                }
            ]
        },
        "scenarios": [{"name": "Browse", "steps": [{"name": "Home", "path": "/home"}]}],
        "data_file": {"filename": "users.csv", "fields": ["email"], "row_count": 3},
        "load_profile": PROFILE,
    },
}


def test_f6_plans_render_and_export_as_before():
    """F6 plans (env headers, plain OAuth secret, sign-in, bypass, browser fills): the k6 script,
    the export script and the exported plan are unchanged."""
    expected = {
        "headers_oauth_bodies": ("9dc5757349f14023", "4cf3706dc773d813", "4ad5fc9c0cc37c3c", "50aa369f2957dffe"),
        "sign_in_bypass_browser": ("98006207549f4fa2", "7c69c5d39d914b97", "4f92cc18491d5995", "98006207549f4fa2"),
    }
    secrets = {
        "headers_oauth_bodies": ["PERF_FILL_BOT", "PERF_OAUTH_CLIENT_SECRET"],
        "sign_in_bypass_browser": ["PERF_FILL_BOT_BYPASS", "PERF_FILL_PASSWORD", "PERF_FILL_TOTP_SEED"],
    }
    for name, raw in INLINE_PLANS.items():
        model = LoadModel.model_validate(raw)
        script, wired, sanitized = render_export_script(model)
        got = (_short(model.model_dump_json()), _short(render(model)[1]), _short(script))
        assert got + (_short(sanitized.model_dump_json()),) == expected[name], name
        assert sorted(wired) == secrets[name]


def test_plan_without_references_keeps_every_tool_and_its_workload_version():
    raw = copy.deepcopy(INLINE_PLANS["headers_oauth_bodies"])
    del raw["headers"]["X-Bot"]
    model = LoadModel.model_validate(raw)
    assert refs_in(model) == set()
    assert _hashes(model) == [
        "93d9c0112b56153b", "0231f98ad5f915bb", "96b616cccd29e37b", "9deb934407d7b328", "47718f8f674f22cc"
    ]  # fmt: skip
    content = render(model)[1]
    assert (
        script_workload_version(content, model.model_dump_json(), "")
        == hashlib.sha256((content + model.model_dump_json()).encode()).hexdigest()
    )


# ------------------------------------------------------------------------------ k6


def _ref_model() -> LoadModel:
    return _model(
        headers={"X-Api-Key": "${secret:API_KEY}", "Authorization": "Bearer ${secret:TOKEN}"},
        auth={"kind": "client_credentials", "token_url": "/t", "client_id": "c", "client_secret": "${secret:CS}"},
        scenarios=[
            {
                "name": "A",
                "steps": [
                    {
                        "name": "S",
                        "method": "POST",
                        "path": "/p",
                        "headers": {"X-Sig": "k=${secret:SIG}"},
                        "body": {"key": "${secret:BODY_KEY}", "t": "pre ${secret:INNER}`${x"},
                    },
                    {
                        "name": "R",
                        "method": "POST",
                        "path": "/r",
                        "body_format": "raw",
                        "raw_body": "<k a='`'>${secret:RAW}</k>",
                    },
                ],
            }
        ],
    )


def test_k6_reads_references_from_the_environment():
    script = render(_ref_model())[1]
    assert "${secret:" not in script
    assert "const HEADERS = { \"X-Api-Key\": (__ENV.PERF_FILL_API_KEY || ''), " in script
    assert "\"Authorization\": `Bearer ${(__ENV.PERF_FILL_TOKEN || '')}`" in script
    assert "\"X-Sig\": `k=${(__ENV.PERF_FILL_SIG || '')}`" in script
    assert "\"key\": (__ENV.PERF_FILL_BODY_KEY || '')" in script
    assert "`pre ${(__ENV.PERF_FILL_INNER || '')}\\`\\${x`" in script
    assert "const payload = `<k a='\\`'>${(__ENV.PERF_FILL_RAW || '')}</k>`;" in script
    assert "const PERFAGENT_CLIENT_SECRET = (__ENV.PERF_FILL_CS || '');" in script
    assert "Set PERF_FILL_CS before running this script." in script
    assert "PERF_OAUTH_CLIENT_SECRET" not in script


def test_env_spelling_renders_the_same_as_secret_spelling():
    secret = render(_model(headers={"Authorization": "Bearer ${secret:TOKEN}"}))[1]
    env = render(_model(headers={"Authorization": "Bearer ${env:PERF_FILL_TOKEN}"}))[1]
    assert secret == env


def test_plain_client_secret_stays_on_the_oauth_variable():
    script = render(
        _model(auth={"kind": "client_credentials", "token_url": "/t", "client_id": "c", "client_secret": "plain"})
    )[1]
    assert "(__ENV.PERF_OAUTH_CLIENT_SECRET || '')" in script and "plain" not in script


# ----------------------------------------------------------------------- other tools


@pytest.mark.parametrize("tool", ["jmeter", "gatling", "locust"])
@pytest.mark.parametrize(
    "plan",
    [
        lambda: _plan(headers={"X-Api-Key": "${secret:API_KEY}"}),
        lambda: _with_step(headers={"Authorization": "Bearer ${secret:TOKEN}"}),
        lambda: _with_step(body={"key": "${secret:KEY}"}),
        lambda: _with_step(body_format="raw", raw_body="k=${secret:KEY}"),
        lambda: _plan(
            auth={"kind": "client_credentials", "token_url": "/t", "client_id": "c", "client_secret": "${secret:CS}"}
        ),
        # The ${env:} spelling: JMeter and Gatling drop every header, Locust drops an unfilled one.
        lambda: _plan(headers={"X-Bot": "${env:PERF_FILL_BOT}"}),
    ],
    ids=["header", "step-header", "body", "raw-body", "client-secret", "env-header"],
)
def test_other_tools_refuse_plans_with_references(tool, plan):
    from perfagent.contracts.artifacts import PlanArtifact
    from perfagent.generator import generate_script

    model = LoadModel.model_validate(plan())
    with pytest.raises(SecretsNeedK6, match="Secrets can be used in k6 tests only for now"):
        generate_script(PlanArtifact(load_model=model), tool=tool)
    assert render(model, "k6")[0] == "loadtest.js"


def test_other_tools_still_render_plans_without_references():
    model = _model(
        headers={"Accept": "application/json"}, access={"bypass_header": {"name": "X-Load", "env": "PERF_FILL_B"}}
    )
    for tool in ("jmeter", "gatling", "locust"):
        assert render(model, tool)[1]


def test_generate_route_refuses_other_tools_with_422(client):  # noqa: F811
    from tests.test_api import _plan_body

    plan = client.post("/api/plan", json=_plan_body()).json()
    model = copy.deepcopy(plan["load_model"])
    model["headers"] = {"X-Api-Key": "${secret:API_KEY}"}
    reply = client.post(f"/api/plan/{plan['plan_id']}/generate", json={"tool": "jmeter", "load_model": model})
    assert reply.status_code == 422
    assert "Secrets can be used in k6 tests only for now" in reply.json()["detail"]
    reply = client.post(f"/api/plan/{plan['plan_id']}/generate", json={"tool": "k6", "load_model": model})
    assert reply.status_code == 200, reply.text
    assert "(__ENV.PERF_FILL_API_KEY || '')" in reply.json()["content"]


# ------------------------------------------------------------------------------ export


def test_export_lists_references_as_ci_secrets(tmp_path, monkeypatch):
    model = _ref_model()
    assert {"PERF_FILL_API_KEY", "PERF_FILL_CS", "PERF_FILL_RAW"} <= set(hidden_value_names(model))
    # References are names, not literals: no PERF_HEADER_ secret and no literal warning.
    assert not is_secret_header("X-Api-Key", "${secret:API_KEY}")
    assert literal_secret_warnings(model) == []
    script, secrets, sanitized = render_export_script(model)
    expected = {f"PERF_FILL_{n}" for n in ("API_KEY", "TOKEN", "CS", "SIG", "BODY_KEY", "INNER", "RAW")}
    assert set(secrets) == expected
    assert "PERF_OAUTH_CLIENT_SECRET" not in script
    assert "const REQUIRED_SECRETS = [" in script and "'PERF_FILL_CS'" in script
    assert sanitized.auth.client_secret == "${secret:CS}"
    assert sanitized.headers["X-Api-Key"] == "${secret:API_KEY}"

    monkeypatch.setenv("PERF_FILL_API_KEY", "real-api-key-value-123")
    result = build_framework(
        tmp_path, framework_name="perf", test_name="shop", model=model, plan_id="p" * 32, script_id="s" * 32
    )
    assert set(result.required_secrets) == expected
    files = {
        "github": tmp_path / ".github" / "workflows" / "perf-perf.yml",
        "azure": tmp_path / "perf" / "ci" / "azure-pipelines.yml",
        "jenkins": tmp_path / "perf" / "ci" / "Jenkinsfile",
        "gitlab": tmp_path / "perf" / "ci" / "gitlab-ci.yml",
    }
    for ci, path in files.items():
        text = path.read_text()
        for name in expected:
            assert name in text, (ci, name)
    written = "".join(p.read_text(errors="ignore") for p in tmp_path.rglob("*") if p.is_file())
    assert "real-api-key-value-123" not in written


def test_export_refuses_to_write_a_store_value(tmp_path):
    model = _ref_model()
    # The value is the target host here, so it would be written: the export stops.
    with pytest.raises(ExportError, match="would be written"):
        build_framework(
            tmp_path,
            framework_name="perf",
            test_name="shop",
            model=model,
            plan_id="p" * 32,
            script_id="s" * 32,
            store_values=["shop.example.test"],
        )
    other = tmp_path / "other"
    other.mkdir()
    build_framework(
        other,
        framework_name="perf",
        test_name="shop",
        model=model,
        plan_id="p" * 32,
        script_id="s" * 32,
        store_values=["never-written-anywhere-1234"],
    )


# --------------------------------------------------------------------------- redaction


def test_redaction_keeps_references():
    ref = "${secret:API_KEY_FOR_PAYMENTS_PROD}"
    assert redact_text(ref) == ref
    assert redact_text(f'{{"api_key": "{ref}"}}') == f'{{"api_key": "{ref}"}}'
    assert redact_text(f"Authorization: Bearer {ref}") == f"Authorization: Bearer {ref}"
    assert redact_text("${env:PERF_FILL_API_KEY_FOR_PAYMENTS_PROD}") == "${env:PERF_FILL_API_KEY_FOR_PAYMENTS_PROD}"
    result = redact({"headers": {"X-Api-Key": ref}, "client_secret": ref})
    assert result.text == {"headers": {"X-Api-Key": ref}, "client_secret": ref}
    # Real values are still removed.
    assert "sk-live" not in redact_text("api_key: sk-liveABCDEFGHIJKLMNOPQRSTUV")
    assert "abcdef123456" not in redact_text("Authorization: Bearer abcdef123456")


def test_remove_secrets_keeps_exact_references_only():
    ref = "${secret:API_KEY_FOR_PAYMENTS_PROD}"
    kept = remove_secrets({"api_key": ref, "token": "${env:PERF_FILL_TOKEN}", "password": "hunter2-real"})
    assert kept == {"api_key": ref, "token": "${env:PERF_FILL_TOKEN}", "password": "[removed]"}
    assert remove_secrets({"api_key": f"x{ref}"})["api_key"] == "[removed]"
    assert remove_credentials(f"Authorization: Bearer {ref}") == f"Authorization: Bearer {ref}"
    assert remove_credentials("Authorization: Bearer abcdef123456") == "Authorization: Bearer [removed]"


# ------------------------------------------------------------------- AI-invented references


def test_mentioned_names_reads_every_spelling():
    assert mentioned_names("a ${secret:A} b ${env:PERF_FILL_B} __ENV.PERF_FILL_C PERF_FILL_D") == {
        "PERF_FILL_A", "PERF_FILL_B", "PERF_FILL_C", "PERF_FILL_D"
    }  # fmt: skip
    check_not_invented(["${secret:A}"], {"x": "${env:PERF_FILL_A}"})
    with pytest.raises(InventedSecret, match=INVENTED_MESSAGE):
        check_not_invented(["${secret:A}"], {"x": "${secret:B}"})


class _Provider:
    name = "fake"

    def __init__(self, answer):
        self.answer = answer

    def structured(self, *, response_model, system, user):
        return self.answer(response_model, user)


def test_refine_refuses_an_invented_reference_with_422():
    from perfagent.api.assist_routes import propose_change
    from perfagent.planner.refine import RefinedPlan

    base = _model(headers={"X-Api-Key": "${secret:API_KEY}"})

    def answer(model, user):
        changed = base.model_copy(deep=True)
        changed.headers = {**changed.headers, "X-Other": "${secret:PAYMENTS_KEY}"}
        return RefinedPlan(load_model=changed, explanation="Added a header.")

    with pytest.raises(HTTPException) as caught:
        propose_change("p" * 32, base, "add a check that the order id exists", _Provider(answer))
    assert caught.value.status_code == 422 and caught.value.detail == INVENTED_MESSAGE


def test_refine_keeps_a_reference_the_tester_named():
    from perfagent.planner.refine import RefinedPlan, refine_plan

    base = _model()

    def answer(model, user):
        changed = base.model_copy(deep=True)
        changed.headers = {"X-Api-Key": "${secret:API_KEY}"}
        return RefinedPlan(load_model=changed, explanation="Added the header.")

    proposed, _, _ = refine_plan(base, "send header X-Api-Key with ${secret:API_KEY}", _Provider(answer))
    assert proposed.headers["X-Api-Key"] == "${secret:API_KEY}"


def test_planner_refuses_an_invented_reference():
    from perfagent.planner import PlanRequest, draft_plan

    request = PlanRequest.model_validate(
        {
            "target_base_url": "https://shop.example.test",
            "goal": "buy",
            "max_users": 5,
            "duration_seconds": 60,
            "endpoints": [{"method": "GET", "path": "/home"}],
        }
    )

    def answer(model, user):
        return _model(
            headers={"X-Api-Key": "${secret:API_KEY}"},
            scenarios=[{"name": "A", "steps": [{"name": "Home", "path": "/home"}]}],
        )

    with pytest.raises(InventedSecret):
        draft_plan(request, _Provider(answer))


def test_improvements_refuse_an_invented_reference():
    from perfagent.planner.improve import AISuggestion, AISuggestions, ai_suggestions

    def answer(model, user):
        return AISuggestions(
            suggestions=[AISuggestion(title="Key", why="Auth.", instruction="Send ${secret:ADMIN_KEY} as X-Key")]
        )

    with pytest.raises(InventedSecret):
        ai_suggestions(_model(), _Provider(answer), [])


def test_script_fix_refuses_an_invented_reference():
    from perfagent.planner.script_fix import AiScriptEdit, AiScriptFix, ScriptFixError, propose_script_fix

    script = "const a = 1;\nexport default function () { http.get('x'); }\n"

    def answer(model, user):
        return AiScriptFix(
            edits=[AiScriptEdit(old_text="const a = 1;", new_text="const a = __ENV.PERF_FILL_ADMIN;")],
            summary="Read a value.",
        )

    with pytest.raises(ScriptFixError, match=INVENTED_MESSAGE):
        propose_script_fix(script, {}, [], _Provider(answer))

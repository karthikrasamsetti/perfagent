"""Locust journeys run in order; Locust, JMeter and Gatling are labelled experimental."""

from __future__ import annotations

import ast
import sys
import types
import xml.dom.minidom

import pytest

from perfagent.contracts.load_model import (
    Assertion,
    DataFile,
    Extract,
    LoadModel,
    LoadProfile,
    Scenario,
    Stage,
    Step,
    ThinkTime,
    Threshold,
)
from perfagent.generator import render
from perfagent.generator.catalog import TOOLS, tool_details
from tests.test_api import client  # noqa: F401,F811  (isolated SQLite API client fixture)


def _model(**kw) -> LoadModel:
    base = dict(
        target_base_url="http://shop.test",
        headers={"Authorization": "Bearer ${token}", "X-Client": "perf"},
        scenarios=[
            Scenario(
                name="checkout flow",
                think_time=ThinkTime(min_seconds=0.5, max_seconds=1.5),
                steps=[
                    Step(
                        name="login",
                        method="POST",
                        path="/login",
                        body={"user": "${username}", "remember": True, "note": None},
                        extract=[Extract(var="token", path="auth.token")],
                    ),
                    Step(
                        name="open cart",
                        path="/cart/${token}",
                        extract=[Extract(var="cart_id", path="items[0].id")],
                        assertions=[Assertion(kind="json_path", op="exists", path="items[0].id")],
                    ),
                    Step(
                        name="pay",
                        method="POST",
                        path="/pay",
                        body={"cart": "${cart_id}", "qty": 2},
                        assertions=[Assertion(kind="status", value="201")],
                    ),
                ],
            )
        ],
        load_profile=LoadProfile(stages=[Stage(duration_seconds=10, target_users=2)]),
        thresholds=[Threshold(metric="p95_ms", op="<", value=800), Threshold(metric="error_rate", op="<", value=0.01)],
        data_file=DataFile(filename="users.csv", fields=["username"], row_count=2, row_mode="sequential"),
    )
    base.update(kw)
    return LoadModel(**base)


# ------------------------------------------------------------- a stand-in for Locust


class _FakeResponse:
    def __init__(self, status, payload=None, text=""):
        self.status_code = status
        self._payload = payload
        self.text = text
        self.headers = {}
        self.cookies = {}
        self.outcome = None

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload

    def success(self):
        self.outcome = "success"

    def failure(self, message):
        self.outcome = "failure: " + message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.sent = []
        self.verify = True

    def request(self, method, path, **kwargs):
        response = self.responses[len(self.sent) % len(self.responses)]
        self.sent.append((method, path, kwargs))
        return response


def _install_fake_locust(monkeypatch):
    locust = types.ModuleType("locust")
    exception = types.ModuleType("locust.exception")

    class StopUser(Exception):
        pass

    class _Base:
        pass

    def task(fn):
        fn.locust_task = True
        return fn

    listeners = []
    locust.HttpUser = type("HttpUser", (_Base,), {})
    locust.LoadTestShape = type("LoadTestShape", (_Base,), {})
    locust.SequentialTaskSet = type("SequentialTaskSet", (_Base,), {})
    locust.between = lambda lo, hi: (lo, hi)
    locust.task = task
    locust.events = types.SimpleNamespace(
        quitting=types.SimpleNamespace(add_listener=lambda f: listeners.append(f) or f)
    )
    exception.StopUser = StopUser
    monkeypatch.setitem(sys.modules, "locust", locust)
    monkeypatch.setitem(sys.modules, "locust.exception", exception)
    return listeners


def _load(tmp_path, monkeypatch, model, data="username\nalice\nbob\n"):
    listeners = _install_fake_locust(monkeypatch)
    _, source = render(model, "locust")
    path = tmp_path / "locustfile.py"
    path.write_text(source)
    if data is not None:
        (tmp_path / "users.csv").write_text(data)
    namespace = {"__file__": str(path), "__name__": "generated_locustfile"}
    exec(compile(source, str(path), "exec"), namespace)
    return namespace, listeners


def _journey(namespace, class_name, fake):
    cls = namespace[class_name]
    journey = cls.__new__(cls)
    journey.client = fake
    journey.user = types.SimpleNamespace()
    tasks = [fn for fn in vars(cls).values() if getattr(fn, "locust_task", False)]
    journey.on_start()
    return journey, tasks


# ------------------------------------------------------------------------ Locust


def test_locust_journey_is_a_sequential_task_set_with_steps_in_order():
    _, source = render(_model(), "locust")
    ast.parse(source)
    assert "class CheckoutFlowJourney(Journey):" in source
    assert "class Journey(SequentialTaskSet):" in source
    assert "tasks = [CheckoutFlowJourney]" in source
    order = [source.index(f"def step_{i}_") for i in (1, 2, 3)]
    assert order == sorted(order)
    assert "wait_time = between(0.5, 1.5)" in source
    assert "EXPERIMENTAL" in source


def test_locust_runs_steps_in_order_with_captures_headers_and_data(tmp_path, monkeypatch):
    namespace, _ = _load(tmp_path, monkeypatch, _model())
    responses = [
        _FakeResponse(200, {"auth": {"token": "tok-1"}}),
        _FakeResponse(200, {"items": [{"id": 77}]}),
        _FakeResponse(201, {}),
    ]
    fake = _FakeClient(responses)
    journey, tasks = _journey(namespace, "CheckoutFlowJourney", fake)
    for fn in tasks:
        fn(journey)

    methods_paths = [(m, p) for m, p, _ in fake.sent]
    assert methods_paths == [("POST", "/login"), ("GET", "/cart/tok-1"), ("POST", "/pay")]
    login, cart, pay = (kwargs for _, _, kwargs in fake.sent)
    assert "Authorization" not in login["headers"]  # no token yet
    assert login["json"] == {"user": "alice", "remember": True, "note": None}  # data row, types kept
    assert cart["headers"]["Authorization"] == "Bearer tok-1"  # captured value in header
    assert cart["headers"]["X-Client"] == "perf"
    assert pay["json"] == {"cart": 77, "qty": 2}  # number stays a number
    assert [r.outcome for r in responses] == [None, None, "success"]  # expected 201 accepted

    # The next iteration starts again at step 1 with the next data row and fresh captures.
    for fn in tasks[:1]:
        fn(journey)
    assert fake.sent[-1][2]["json"]["user"] == "bob"
    assert journey.variables == {"username": "bob", "token": "tok-1"}


def test_locust_marks_failed_checks(tmp_path, monkeypatch):
    namespace, _ = _load(tmp_path, monkeypatch, _model())
    responses = [
        _FakeResponse(200, {"auth": {"token": "t"}}),
        _FakeResponse(200, {"items": []}),
        _FakeResponse(500, {}),
    ]
    fake = _FakeClient(responses)
    journey, tasks = _journey(namespace, "CheckoutFlowJourney", fake)
    for fn in tasks:
        fn(journey)
    assert responses[1].outcome == "failure: items[0].id is missing"
    assert responses[2].outcome.startswith("failure: status 500")


def test_locust_unique_rows_stop_the_user_when_exhausted(tmp_path, monkeypatch):
    model = _model(data_file=DataFile(filename="users.csv", fields=["username"], row_mode="unique"))
    namespace, _ = _load(tmp_path, monkeypatch, model, data="username\nonly-one\n")
    fake = _FakeClient([_FakeResponse(200, {"auth": {"token": "t"}})])
    journey, tasks = _journey(namespace, "CheckoutFlowJourney", fake)
    tasks[0](journey)
    with pytest.raises(sys.modules["locust.exception"].StopUser):
        tasks[0](journey)


def test_locust_thresholds_fail_the_process(tmp_path, monkeypatch):
    namespace, listeners = _load(tmp_path, monkeypatch, _model())
    total = types.SimpleNamespace(
        num_requests=10,
        avg_response_time=100,
        max_response_time=2000,
        fail_ratio=0.2,
        get_response_time_percentile=lambda q: 900,
    )
    environment = types.SimpleNamespace(stats=types.SimpleNamespace(total=total), process_exit_code=None)
    listeners[0](environment)
    assert environment.process_exit_code == 1


def test_locust_generators_and_unknown_placeholders(tmp_path, monkeypatch):
    namespace, _ = _load(tmp_path, monkeypatch, _model(), data=None)
    user = types.SimpleNamespace(user_number=3, iteration=4)
    fill = namespace["fill"]
    assert fill("${sequential}", {}, user) == 3000004
    assert len(fill("${uuid}", {}, user)) == 36
    assert 1 <= fill("${randomInt(1,3)}", {}, user) <= 3
    assert fill("id-${missing}", {}, user) == "id-${missing}"


def test_locust_class_names_never_shadow_the_runtime():
    model = _model(
        data_file=None,
        headers={},
        scenarios=[
            Scenario(name="Journey", steps=[Step(name="a", path="/a")]),
            Scenario(name="journey", steps=[Step(name="a", path="/b"), Step(name="a", path="/c")]),
        ],
    )
    _, source = render(model, "locust")
    ast.parse(source)
    assert "class Journey(HttpUser)" not in source
    assert "def step_1_a(self)" in source and "def step_2_a(self)" in source


# -------------------------------------------------------- experimental labels and API


def test_experimental_tools_are_labelled_in_their_output():
    model = _model(data_file=None)
    for tool in ("locust", "jmeter", "gatling"):
        _, content = render(model, tool)
        assert "EXPERIMENTAL" in content, tool
        assert TOOLS[tool].known_gaps[0] in content, tool
    _, k6 = render(model, "k6")
    assert "EXPERIMENTAL" not in k6
    _, jmx = render(model, "jmeter")
    xml.dom.minidom.parseString(jmx)  # the comment keeps the plan valid XML


def test_catalog_lists_every_tool():
    details = {d["tool"]: d for d in tool_details(["k6", "gatling", "jmeter", "locust"])}
    assert details["k6"]["primary"] and not details["k6"]["experimental"]
    assert details["k6"]["known_gaps"] == []
    for tool in ("locust", "jmeter", "gatling"):
        assert details[tool]["experimental"] and details[tool]["known_gaps"]
        assert not details[tool]["runs_in_perfagent"]


def test_tools_api_exposes_experimental_details(client):  # noqa: F811
    body = client.get("/api/tools").json()
    assert body["tools"][0] == "k6"
    by_tool = {d["tool"]: d for d in body["details"]}
    assert by_tool["locust"]["experimental"] is True and by_tool["locust"]["known_gaps"]
    assert by_tool["k6"]["experimental"] is False


def test_generate_api_says_when_output_is_experimental(client):  # noqa: F811
    from tests.test_api import _plan_body

    plan = client.post("/api/plan", json=_plan_body()).json()
    k6 = client.post(f"/api/plan/{plan['plan_id']}/generate", json={"tool": "k6"}).json()
    assert k6["experimental"] is False and k6["known_gaps"] == []
    locust = client.post(f"/api/plan/{plan['plan_id']}/generate", json={"tool": "locust"}).json()
    assert locust["experimental"] is True and locust["known_gaps"]
    assert "SequentialTaskSet" in locust["content"]

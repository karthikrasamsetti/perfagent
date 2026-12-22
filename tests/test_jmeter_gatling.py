"""Tests for the JMeter and Gatling renderers."""

from __future__ import annotations

import xml.dom.minidom

from perfagent.contracts.load_model import (
    Assertion,
    LoadModel,
    LoadProfile,
    LoadProfileType,
    Scenario,
    Stage,
    Step,
)
from perfagent.generator.gatling_renderer import render_gatling
from perfagent.generator.jmeter_renderer import render_jmeter


def _model():
    return LoadModel(
        target_base_url="https://api.shop.com:8443/v1",
        scenarios=[
            Scenario(name="Browsing", weight=0.7, steps=[Step(name="view", method="GET", path="/products")]),
            Scenario(
                name="Checkout",
                weight=0.3,
                steps=[
                    Step(
                        name="login",
                        method="POST",
                        path="/login",
                        body={"user": "demo"},
                        assertions=[Assertion(kind="status", op="eq", value="200")],
                    ),
                    Step(
                        name="pay",
                        method="POST",
                        path="/checkout",
                        body={"order": "${uuid}", "amt": "${randomInt(1,100)}"},
                        assertions=[Assertion(kind="body_contains", value="orderId")],
                    ),
                ],
            ),
        ],
        load_profile=LoadProfile(
            type=LoadProfileType.RAMP,
            stages=[
                Stage(duration_seconds=4, target_users=10),
                Stage(duration_seconds=12, target_users=10),
                Stage(duration_seconds=4, target_users=0),
            ],
        ),
    )


def test_jmeter_valid_xml():
    jmx = render_jmeter(_model())
    xml.dom.minidom.parseString(jmx)  # raises if not well-formed


def test_jmeter_has_thread_groups_and_host():
    jmx = render_jmeter(_model())
    assert "Browsing" in jmx and "Checkout" in jmx
    assert "ThreadGroup" in jmx
    assert "api.shop.com" in jmx and "8443" in jmx


def test_jmeter_maps_generators_and_assertions():
    jmx = render_jmeter(_model())
    assert "__UUID()" in jmx
    assert "__Random(1,100)" in jmx
    assert "ResponseAssertion" in jmx


def test_gatling_simulation_structure():
    sc = render_gatling(_model())
    assert "extends Simulation" in sc
    assert 'scenario("Browsing")' in sc
    assert ".exec(http(" in sc
    assert "rampUsers" in sc


def test_gatling_checks():
    sc = render_gatling(_model())
    assert "status.in(200 to 399)" in sc
    assert "status.is(200)" in sc
    assert 'substring("orderId")' in sc


# ---- security review findings 7 and 8: plan text cannot become code in exports ----

import re  # noqa: E402

_EVIL = 'x"); val pwned = sys.process.Process("id").!!; ("'
_GROOVY = "${__groovy(Runtime.getRuntime().exec('id'))}"


def _hostile():
    return LoadModel(
        target_base_url="https://api.shop.com",
        scenarios=[
            Scenario(
                name='Buy" + evil\nnext',
                steps=[
                    Step(
                        name=_EVIL + _GROOVY,
                        method="POST",
                        path="/a" + _EVIL + _GROOVY,
                        body={"note": 'he said "hi" \\ ' + _GROOVY, "n": "${randomInt(1,${__groovy(1)})}"},
                        assertions=[
                            Assertion(kind="status", op="eq", value="200); exec(evil"),
                            Assertion(kind="body_contains", op="contains", value=_EVIL + _GROOVY),
                        ],
                    )
                ],
            )
        ],
        load_profile=LoadProfile(type=LoadProfileType.RAMP, stages=[Stage(duration_seconds=10, target_users=1)]),
    )


def _scala_strings_closed(code: str) -> list[str]:
    """Every "..." literal on each line, honouring backslash escapes."""
    return re.findall(r'"(?:[^"\\\n]|\\.)*"', code)


def test_gatling_keeps_hostile_text_inside_string_literals():
    code = render_gatling(_hostile())
    # Removing every string literal leaves no trace of the injected code.
    outside = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', code)
    assert "sys.process" not in outside
    assert "pwned" not in outside
    assert "+ evil" not in outside  # the val name Buy_evil_next is a sanitised identifier
    # A non-numeric status check is dropped; it is only named in a // comment, never in code.
    assert "exec(evil" not in "\n".join(line.split("//", 1)[0] for line in code.splitlines())
    assert _scala_strings_closed(code)


def test_jmeter_never_lets_plan_text_call_a_function():
    jmx = render_jmeter(_hostile())
    xml.dom.minidom.parseString(jmx)  # still well-formed XML
    # The only functions left are the ones PerfAgent writes itself.
    calls = set(re.findall(r"\$\{(__\w+)", jmx))
    assert calls <= {"__char", "__UUID", "__time", "__Random", "__RandomString"}
    assert "__groovy" not in "".join(re.findall(r"\$\{__\w+\([^)]*\)\}", jmx)).replace("__char(36)", "")
    assert "${__groovy" not in jmx
    assert "${__Random(1,${" not in jmx


def test_jmeter_keeps_ordinary_variables_and_generators():
    jmx = render_jmeter(_model())
    assert "${__UUID()}" in jmx
    assert "${__Random(1,100)}" in jmx

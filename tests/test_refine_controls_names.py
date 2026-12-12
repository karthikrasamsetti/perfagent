"""Ask AI keeps the test and journey names and per-request headers unless the tester asked."""

from perfagent.contracts.load_model import LoadModel
from perfagent.planner.refine import apply_refine_controls

BASE = {
    "test_name": "Checkout 🛒",
    "target_base_url": "https://shop.example.test",
    "load_profile": {"stages": [{"duration_seconds": 10, "target_users": 1}]},
    "scenarios": [
        {
            "name": "Buy 🛒",
            "weight": 1,
            "steps": [
                {
                    "name": "Cart",
                    "method": "POST",
                    "path": "/carts",
                    "headers": {"X-A": "1"},
                    "assertions": [{"kind": "status", "op": "eq", "value": "201"}],
                }
            ],
        }
    ],
}


def _proposed(**changes):
    data = {
        **BASE,
        "scenarios": [
            dict(
                BASE["scenarios"][0],
                name="\u001f6d2",
                steps=[
                    dict(
                        BASE["scenarios"][0]["steps"][0],
                        headers={},
                        assertions=[
                            {"kind": "status", "op": "eq", "value": "201"},
                            {"kind": "json_path", "op": "exists", "path": "id"},
                        ],
                    )
                ],
            )
        ],
    }
    data.update(test_name="6d2", **changes)
    return LoadModel.model_validate(data)


def test_names_and_headers_are_kept_when_not_asked():
    model, _ = apply_refine_controls(
        LoadModel.model_validate(BASE), _proposed(), "In step 1 add a check that id exists"
    )
    assert model.test_name == "Checkout 🛒" and model.scenarios[0].name == "Buy 🛒"
    assert model.scenarios[0].steps[0].headers == {"X-A": "1"}
    assert len(model.scenarios[0].steps[0].assertions) == 2


def test_a_rename_request_is_honoured():
    model, _ = apply_refine_controls(LoadModel.model_validate(BASE), _proposed(), "Rename the test to 6d2")
    assert model.test_name == "6d2"


def test_think_time_stays_unless_the_tester_asked_about_pauses():
    base = LoadModel.model_validate(BASE)
    paused = BASE["scenarios"][0]["steps"][0] | {"think_time": {"min_seconds": 1, "max_seconds": 3}, "body": {"x": 1}}
    proposed = LoadModel.model_validate(BASE | {"scenarios": [BASE["scenarios"][0] | {"steps": [paused]}]})
    kept, _ = apply_refine_controls(base, proposed, "In step 'Cart', add the body field x with the value 1")
    assert kept.scenarios[0].steps[0].think_time is None and kept.scenarios[0].steps[0].body == {"x": 1}
    asked, _ = apply_refine_controls(base, proposed, "Add a pause of 1 to 3 seconds after Cart")
    assert asked.scenarios[0].steps[0].think_time is not None

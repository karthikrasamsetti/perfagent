"""F5 batch 1: rows made from a spec, and the data file contract that carries it."""

from __future__ import annotations

import ast
import csv
import io
import sys
import time
from pathlib import Path

import pytest

from perfagent.contracts.load_model import DataFile
from perfagent.data import generate
from perfagent.data.generate import check_spec, generate_csv, run_tag

SPEC = {
    "rows": 5,
    "seed": 7,
    "start": 98,
    "columns": [
        {"name": "email", "kind": "pattern", "pattern": "user{n:04}+{run}@example.test"},
        {"name": "plan", "kind": "pick", "values": ["basic", "pro", "team"]},
        {"name": "qty", "kind": "number", "min": 1, "max": 3},
        {"name": "code", "kind": "text", "length": 8},
        {"name": "password", "kind": "env", "env": "PERF_FILL_PASSWORD"},
    ],
}


def rows(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def test_rows_follow_the_spec_and_never_hold_env_values():
    made = rows(generate_csv(SPEC, "run1"))
    assert len(made) == 5 and list(made[0]) == ["email", "plan", "qty", "code"]
    assert [r["email"] for r in made] == [f"user{n:04}+run1@example.test" for n in range(98, 103)]
    assert all(r["plan"] in {"basic", "pro", "team"} and r["qty"] in {"1", "2", "3"} for r in made)
    assert all(len(r["code"]) == 8 and set(r["code"]) <= set(generate.TEXT_ALPHABET) for r in made)
    assert "password" not in generate_csv(SPEC, "run1")


def test_same_spec_and_tag_give_the_same_rows_and_a_new_run_new_emails():
    assert generate_csv(SPEC, "a") == generate_csv(SPEC, "a")
    first, second = rows(generate_csv(SPEC, "a")), rows(generate_csv(SPEC, "b"))
    assert {r["email"] for r in first}.isdisjoint({r["email"] for r in second})
    assert [r["plan"] for r in first] == [r["plan"] for r in second]  # only {run} changes
    reseeded = rows(generate_csv({**SPEC, "seed": 8}, "a"))
    assert [r["code"] for r in reseeded] != [r["code"] for r in first]
    # Adding a column does not change the values of the others.
    wider = {**SPEC, "columns": SPEC["columns"] + [{"name": "extra", "kind": "text", "length": 4}]}
    assert [r["code"] for r in rows(generate_csv(wider, "a"))] == [r["code"] for r in first]


def test_run_tag_is_short_and_file_safe(monkeypatch):
    for name in ("PERFAGENT_RUN_TAG", "GITHUB_RUN_ID", "BUILD_BUILDID"):
        monkeypatch.delenv(name, raising=False)
    assert run_tag() == "local"
    assert run_tag("ab/cd..ef-123456789") == "abcdef-1"
    monkeypatch.setenv("GITHUB_RUN_ID", "1234567890")
    assert run_tag() == "12345678"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"rows": 0}, "rows: a whole number from 1 to 100,000."),
        ({"rows": 100_001}, "rows: a whole number"),
        ({"rows": True}, "rows: a whole number"),
        ({"seed": -1}, "seed:"),
        ({"extra": 1}, "Unknown keys: extra."),
        ({"columns": []}, "columns: 1 to 12 columns."),
        ({"columns": [{"name": "a", "kind": "text", "length": 4}] * 13}, "columns: 1 to 12"),
        ({"columns": [{"name": "1a", "kind": "text", "length": 4}]}, "a name of letters"),
        (
            {"columns": [{"name": "a", "kind": "text", "length": 4}, {"name": "A", "kind": "text", "length": 4}]},
            "used twice",
        ),
        ({"columns": [{"name": "a", "kind": "pattern", "pattern": "x{m}"}]}, "only {n}, {n:06} (padded) and {run}"),
        ({"columns": [{"name": "a", "kind": "pattern", "pattern": "x{n:013}"}]}, "only {n}"),
        ({"columns": [{"name": "a", "kind": "pattern", "pattern": "x\n{n}"}]}, "no line breaks"),
        ({"columns": [{"name": "a", "kind": "pick", "values": []}]}, "1 to 50 values"),
        ({"columns": [{"name": "a", "kind": "number", "min": 5, "max": 1}]}, "min must not be above max."),
        ({"columns": [{"name": "a", "kind": "number", "min": 1.5, "max": 2}]}, "whole numbers"),
        ({"columns": [{"name": "a", "kind": "text", "length": 3}]}, "a length from 4 to 32."),
        ({"columns": [{"name": "a", "kind": "env", "env": "AWS_SECRET"}]}, "PERF_FILL_PASSWORD"),
        ({"columns": [{"name": "a", "kind": "env", "env": "PERF_FILL_A"}]}, "at least one column that is not"),
        ({"columns": [{"name": "a", "kind": "text", "length": 4, "pattern": "x"}]}, "unknown keys pattern."),
        ({"columns": [{"name": "a", "kind": "sql"}]}, "kind must be one of"),
    ],
)
def test_check_spec_says_what_is_wrong(change, message):
    problems = check_spec({**SPEC, **change})
    assert any(message in problem for problem in problems), problems
    with pytest.raises(ValueError, match=r"\w"):
        generate_csv({**SPEC, **change})


def test_a_hundred_thousand_rows_are_quick():
    spec = {"rows": 100_000, "columns": SPEC["columns"]}
    started = time.perf_counter()
    text = generate_csv(spec, "big")
    assert time.perf_counter() - started < 5
    assert text.count("\n") == 100_001
    assert len({line.split(",")[0] for line in text.splitlines()[1:]}) == 100_000  # every email unique


def test_data_file_takes_its_shape_from_the_generator():
    data = DataFile(filename="users.csv", fields=["ignored"], row_count=9, source_format="json", generator=SPEC)
    assert data.fields == ["email", "plan", "qty", "code", "password"] and data.row_count == 5
    assert data.source_format == "csv"
    with pytest.raises(ValueError, match="use a name ending in .csv"):
        DataFile(filename="users.json", fields=["a"], generator=SPEC)
    with pytest.raises(ValueError, match="Generated rows: rows:"):
        DataFile(filename="users.csv", fields=["a"], generator={**SPEC, "rows": 0})


def test_plans_without_generated_rows_serialise_as_before():
    plain = DataFile(filename="users.csv", fields=["email"], row_count=3)
    assert "generator" not in plain.model_dump() and "generator" not in plain.model_dump_json()
    assert DataFile.model_validate(plain.model_dump()) == plain


def test_the_script_uses_only_the_standard_library(tmp_path):
    source = Path(generate.__file__).read_text()
    imported = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}, imported

    spec_path, out = tmp_path / "data.spec.json", tmp_path / "rows.csv"
    spec_path.write_text(__import__("json").dumps(SPEC))
    assert generate.main([str(spec_path), str(out), "--run", "ci-42"]) == 0
    assert out.read_text() == generate_csv(SPEC, "ci-42")
    spec_path.write_text('{"rows": 0}')
    assert generate.main([str(spec_path), str(out)]) == 1
    assert generate.main([str(spec_path)]) == 2

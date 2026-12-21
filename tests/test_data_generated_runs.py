"""F5 batch 2: generated rows are made at run start, and per-user rows differ across machines."""

from __future__ import annotations

import csv
import io
import os
import subprocess
from types import SimpleNamespace

import pytest

from perfagent.contracts.load_model import DataFile, LoadModel
from perfagent.data.run_data import generator_of, rows_for_run, spec_version
from perfagent.generator.k6_data import CSV_PARSER, _env_columns, k6_user_row
from perfagent.runner.k6_binary import find_k6
from perfagent.runner.process_environment import browser_fill_environment
from tests.test_data_generate import SPEC
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture

PLAN = {
    "target_base_url": "https://shop.example.test",
    "scenarios": [
        {
            "name": "Checkout",
            "steps": [
                {
                    "name": "Sign in",
                    "method": "POST",
                    "path": "/login",
                    "body": {"email": "${email}"},
                    "once_per_user": True,
                },
                {"name": "Cart", "path": "/cart"},
            ],
        }
    ],
    "load_profile": {"stages": [{"duration_seconds": 10, "target_users": 4}]},
    "data_file": {"filename": "users.csv", "fields": ["email"], "generator": SPEC},
}


def model(**data_file) -> LoadModel:
    return LoadModel.model_validate({**PLAN, "data_file": {**PLAN["data_file"], **data_file}})


def test_rows_are_made_per_run_and_stored_files_pass_through():
    plan = model()
    assert generator_of(plan) == SPEC and generator_of(plan.model_dump_json()) == SPEC
    name, first = rows_for_run(plan.model_dump_json(), "", "", "run-a")
    _, second = rows_for_run(plan, "", "", "run-b")
    assert name == "users.csv" and first.startswith("email,plan,qty,code\n")
    assert "+run-a@" in first and "+run-b@" in second
    plain = LoadModel.model_validate({**PLAN, "data_file": {"filename": "users.csv", "fields": ["email"]}})
    assert rows_for_run(plain.model_dump_json(), "users.csv", "email\na@x\n", "x") == ("users.csv", "email\na@x\n")
    assert rows_for_run("", "f.csv", "c", "x") == ("f.csv", "c")


def test_the_snapshot_keeps_the_spec_not_the_rows(setup):  # noqa: F811
    from perfagent.api.run_inputs import freeze_script
    from perfagent.db import get_session

    plan = model()
    script = SimpleNamespace(id="script-generated", content="// k6", filename="loadtest.js")
    with get_session() as session:
        saved = freeze_script(session, script, plan, generated=True)
        session.rollback()
    metadata = __import__("json").loads(saved.metadata_json)
    assert saved.data_filename == "users.csv" and saved.data_content == ""
    assert metadata["data_version"] == spec_version(SPEC)
    assert spec_version({**SPEC, "rows": 6}) != spec_version(SPEC)
    assert spec_version(dict(reversed(list(SPEC.items())))) == spec_version(SPEC)  # key order does not matter


def test_env_columns_reach_k6_and_never_the_file(monkeypatch):
    monkeypatch.setenv("PERF_FILL_PASSWORD", "s3cret")
    monkeypatch.setenv("PERF_FILL_OTHER", "unused")
    assert browser_fill_environment(model()) == {"PERF_FILL_PASSWORD": "s3cret"}
    js = _env_columns(DataFile(filename="users.csv", fields=["x"], generator=SPEC))
    assert js == ".map(function (row) { return Object.assign(row, { \"password\": __ENV.PERF_FILL_PASSWORD || '' }); })"
    assert "s3cret" not in rows_for_run(model(), "", "", "r")[1]


def k6_segment_rows(tmp_path, k6: str, row_mode: str, users: int, rows: int) -> list[str]:
    """Run the same per-user script as two machines (two execution segments) and return
    each user's line, as the exported framework does with Machines = 2."""
    spec = {**SPEC, "rows": rows}
    (tmp_path / "users.csv").write_text(rows_for_run(model(generator=spec), "", "", "seg")[1])
    data_file = DataFile(filename="users.csv", fields=["x"], generator=spec)
    pick = "\n  ".join(k6_user_row(row_mode).splitlines())
    (tmp_path / "test.js").write_text(
        "import exec from 'k6/execution';\nimport { SharedArray } from 'k6/data';\n"
        + CSV_PARSER
        + f"const DATA = new SharedArray('data', function () {{ return perfagentParseDelimited(open('./users.csv'), ','){_env_columns(data_file)}; }});\n"
        + f"export const options = {{ scenarios: {{ s: {{ executor: 'per-vu-iterations', vus: {users}, iterations: 1 }} }} }};\n"
        + "export default function () {\n  "
        + pick
        + "\n  console.log('ROW ' + exec.vu.idInTest + ' ' + row.email + ' ' + row.password);\n}\n"
    )
    lines = []
    for segment in ("0:1/2", "1/2:1"):
        done = subprocess.run(  # noqa: S603 - fixed arguments
            [
                k6,
                "run",
                "--quiet",
                "--no-summary",
                "--log-format",
                "raw",
                "--execution-segment",
                segment,
                "--execution-segment-sequence",
                "0,1/2,1",
                "test.js",
            ],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, "PERF_FILL_PASSWORD": "pw-from-env", "K6_NO_USAGE_REPORT": "true"},
        )
        lines += [line for line in (done.stdout + done.stderr).splitlines() if line.startswith("ROW ")]
        lines += [f"EXIT {done.returncode}"] if done.returncode else []
    return lines


@pytest.mark.skipif(find_k6() is None, reason="needs k6")
def test_real_k6_gives_every_user_on_every_machine_its_own_row(tmp_path):
    lines = k6_segment_rows(tmp_path, find_k6(), "random", users=4, rows=10)
    assert len(lines) == 4, lines
    emails = [line.split()[2] for line in lines]
    assert sorted(emails) == [f"user{n:04}+seg@example.test" for n in range(98, 102)]  # no machine reused a row
    assert {line.split()[3] for line in lines} == {"pw-from-env"}


@pytest.mark.skipif(find_k6() is None, reason="needs k6")
def test_real_k6_unique_rows_stop_instead_of_wrapping(tmp_path):
    lines = k6_segment_rows(tmp_path, find_k6(), "unique", users=4, rows=3)
    emails = [line.split()[2] for line in lines if line.startswith("ROW")]
    # Machine 1 (users 1-2) always finishes; on machine 2 user 4 stops the test, sometimes
    # before user 3 logs. No row is ever used twice and nothing past the last row is read.
    assert 2 <= len(emails) <= 3 and len(set(emails)) == len(emails), lines
    assert set(emails) <= {f"user{n:04}+seg@example.test" for n in range(98, 101)}
    assert any(line.startswith("EXIT") for line in lines)


def test_generated_csv_round_trips_through_the_k6_parser_rules():
    text = rows_for_run(
        model(generator={**SPEC, "columns": [{"name": "email", "kind": "pattern", "pattern": 'a,"b"{n}'}]}), "", "", "q"
    )[1]
    assert [row["email"] for row in csv.DictReader(io.StringIO(text))][:2] == ['a,"b"98', 'a,"b"99']

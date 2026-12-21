"""F5 batch 3: data files up to 25 MiB and 100,000 rows, with how often each column repeats."""

from __future__ import annotations

import json

from perfagent.data.stats import MAX_DATA_BYTES, column_stats, row_limit_problem
from perfagent.db import get_session
from perfagent.db.models import DataFileRow
from tests.test_run_reliability import setup  # noqa: F401 - pytest fixture


def upload(client, text: str, name: str = "users.csv"):
    return client.post("/api/data", files={"file": (name, text.encode(), "text/csv")})


def test_column_stats_count_repeats():
    rows = [{"email": "a", "plan": "pro"}, {"email": "b", "plan": "pro"}, {"email": "a", "plan": "pro"}]
    assert column_stats(["email", "plan"], rows) == {
        "email": {"distinct": 2, "repeats": 1},
        "plan": {"distinct": 1, "repeats": 2},
    }
    assert row_limit_problem(100_000) == ""
    assert row_limit_problem(100_001).startswith("The file has 100,001 rows; the limit is 100,000.")


def test_a_large_file_is_accepted_with_its_repeats(setup):  # noqa: F811
    client, *_ = setup
    # About 7 MiB: over the old 5 MiB limit, well under 25 MiB.
    rows = [f"user{n:06}@example.test,{'x' * 60},{n % 3}" for n in range(99_000)]
    rows += ["user000001@example.test,dup,1"]
    text = "email,note,team\n" + "\n".join(rows) + "\n"
    assert 5 * 1024 * 1024 < len(text) < MAX_DATA_BYTES
    reply = upload(client, text)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["row_count"] == 99_001
    assert body["column_repeats"] == {"email": 1, "note": 99_000 - 1, "team": 99_001 - 3}
    with get_session() as s:
        stored = json.loads(s.get(DataFileRow, body["data_file_id"]).stats_json)
    assert stored["email"] == {"distinct": 99_000, "repeats": 1}


def test_files_over_the_limits_are_refused(setup):  # noqa: F811
    client, *_ = setup
    too_big = "value\n" + ("x" * 1023 + "\n") * (25 * 1024 + 1)
    reply = upload(client, too_big, "values.csv")
    assert reply.status_code == 413 and reply.json()["detail"] == "Files must be 25 MiB or smaller."
    too_many = "id\n" + "\n".join(str(n) for n in range(100_001)) + "\n"
    reply = upload(client, too_many, "ids.csv")
    assert reply.status_code == 413 and "100,001 rows; the limit is 100,000" in reply.json()["detail"]


def test_guided_post_keeps_its_own_smaller_limit(setup):  # noqa: F811
    client, *_ = setup
    six_mib = "name\n" + ("y" * 1023 + "\n") * (6 * 1024)
    reply = client.post("/api/guided-post/columns", files={"file": ("names.csv", six_mib.encode(), "text/csv")})
    assert reply.status_code == 413 and reply.json()["detail"] == "Files must be 5 MiB or smaller."

"""The CSV/TSV reader written into k6 scripts agrees with Python's csv module.

Generated scripts no longer download a parser at run time, so the bundled one has to be
right. Each case is parsed by the real k6 binary and by csv.DictReader.
"""

from __future__ import annotations

import csv
import io
import json
import subprocess

import pytest

from perfagent.generator.k6_data import CSV_PARSER
from perfagent.runner.k6_binary import find_k6

pytestmark = [
    pytest.mark.k6,
    pytest.mark.skipif(not find_k6(), reason="needs an installed k6 binary"),
]

CASES = {
    "plain": "email,password\nuser001@practice.test,Practice-123\n"
    "user002@practice.test,Practice-123\n",
    "quoted": 'name,address,note\n"Rao, Asha","12 MG Road\nBengaluru","She said ""hi"""\n'
    'plain,"",x\n',
    "windows": "\ufeffid,city\r\n1,Pune\r\n\r\n2,Delhi\r\n",
    "short rows": "a,b,c\n1,2\n4,5,6\n",
    "no final newline": "sku,qty\nA1,2\nB2,3",
    "unicode": "name,city\nZoë,Zürich\n名前,東京\n",
}


def _k6_rows(text: str, delimiter: str, workdir) -> list[dict]:
    (workdir / "data.txt").write_text(text, encoding="utf-8", newline="")
    script = (
        CSV_PARSER
        + "\nconst DATA = perfagentParseDelimited(open('./data.txt'), "
        + json.dumps(delimiter)
        + ");\nexport default function () {}\n"
        "export function handleSummary() { return { 'rows.json': JSON.stringify(DATA) }; }\n"
    )
    (workdir / "parse.js").write_text(script)
    subprocess.run(
        [find_k6(), "run", "--quiet", "--iterations", "1", "parse.js"],
        cwd=workdir,
        check=True,
        capture_output=True,
        timeout=60,
    )
    return json.loads((workdir / "rows.json").read_text())


def _python_rows(text: str, delimiter: str) -> list[dict]:
    reader = csv.DictReader(
        io.StringIO(text.removeprefix("\ufeff"), newline=""), delimiter=delimiter, restval=""
    )
    return [dict(row) for row in reader]


@pytest.mark.parametrize("name", list(CASES))
def test_bundled_csv_reader_matches_python(name, tmp_path):
    assert _k6_rows(CASES[name], ",", tmp_path) == _python_rows(CASES[name], ",")


def test_bundled_reader_handles_tab_separated_files(tmp_path):
    text = 'email\tpassword\n"a\tb@x.test"\tp1\nc@x.test\tp2\n'
    assert _k6_rows(text, "\t", tmp_path) == _python_rows(text, "\t")

"""Make test data rows from a small spec (F5). Standard library only.

The same text ships as scripts/make_data.py in exported frameworks, so CI makes the
rows on the runner and the spec, not the rows, is what gets saved and committed.

A spec:
    {"rows": 1000, "seed": 1, "start": 1, "columns": [
        {"name": "email", "kind": "pattern", "pattern": "user{n:05}+{run}@example.test"},
        {"name": "plan", "kind": "pick", "values": ["basic", "pro"]},
        {"name": "qty", "kind": "number", "min": 1, "max": 5},
        {"name": "code", "kind": "text", "length": 8},
        {"name": "password", "kind": "env", "env": "PERF_FILL_PASSWORD"}]}

pattern: {n} is the row number (start, start+1, ...), {n:06} pads it to 6 digits,
{run} is a short tag of this run so two runs do not reuse the same values.
env columns are never written to the file: the script reads them from the
environment at run time, so secrets stay out of files and Git.
The same spec and run tag always give the same rows.
"""

from __future__ import annotations

import csv
import io
import json
import os
import random
import re
import sys

MAX_ROWS = 100_000
MAX_COLUMNS = 12
MAX_PICK_VALUES = 50
KINDS = ("pattern", "pick", "number", "text", "env")
TEXT_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"
_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}$")
_ENV = re.compile(r"^PERF_FILL_[A-Z0-9_]{1,40}$")
_TOKEN = re.compile(r"\{(n(?::0([1-9]|1[0-2]))?|run)\}")
_NUMBER_LIMIT = 10**12


def _int(value, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _pattern_problem(pattern) -> str:
    if not isinstance(pattern, str) or not pattern or len(pattern) > 120:
        return "a pattern of 1 to 120 characters"
    rest = _TOKEN.sub("", pattern)
    if "{" in rest or "}" in rest:
        return "only {n}, {n:06} (padded) and {run} inside braces"
    if any(ord(c) < 32 for c in pattern):
        return "no line breaks or control characters"
    return ""


def check_spec(spec) -> list[str]:
    """Every reason the spec cannot be used; empty when it can."""
    if not isinstance(spec, dict):
        return ["The data spec must be an object."]
    problems = []
    if not _int(spec.get("rows"), 1, MAX_ROWS):
        problems.append(f"rows: a whole number from 1 to {MAX_ROWS:,}.")
    if not _int(spec.get("seed", 1), 0, 2**31 - 1):
        problems.append("seed: a whole number from 0 to 2147483647.")
    if not _int(spec.get("start", 1), 0, 10**9):
        problems.append("start: a whole number from 0 to 1,000,000,000.")
    unknown = set(spec) - {"rows", "seed", "start", "columns"}
    if unknown:
        problems.append("Unknown keys: " + ", ".join(sorted(unknown)) + ".")
    columns = spec.get("columns")
    if not isinstance(columns, list) or not 1 <= len(columns) <= MAX_COLUMNS:
        return problems + [f"columns: 1 to {MAX_COLUMNS} columns."]
    seen = set()
    for index, column in enumerate(columns, 1):
        if not isinstance(column, dict):
            problems.append(f"Column {index} must be an object.")
            continue
        name, kind = column.get("name"), column.get("kind")
        label = f"Column {name!r}" if isinstance(name, str) else f"Column {index}"
        if not isinstance(name, str) or not _NAME.match(name):
            problems.append(f"{label}: a name of letters, digits and _ (up to 40), not starting with a digit.")
        elif name.lower() in seen:
            problems.append(f"{label}: the name is used twice.")
        else:
            seen.add(name.lower())
        allowed = {"name", "kind"} | {
            "pattern": {"pattern"},
            "pick": {"values"},
            "number": {"min", "max"},
            "text": {"length"},
            "env": {"env"},
        }.get(kind, set())
        if kind not in KINDS:
            problems.append(f"{label}: kind must be one of {', '.join(KINDS)}.")
            continue
        extra = set(column) - allowed
        if extra:
            problems.append(f"{label}: unknown keys " + ", ".join(sorted(extra)) + ".")
        if kind == "pattern" and (why := _pattern_problem(column.get("pattern"))):
            problems.append(f"{label}: {why}.")
        if kind == "pick":
            values = column.get("values")
            if (
                not isinstance(values, list)
                or not 1 <= len(values) <= MAX_PICK_VALUES
                or not all(isinstance(v, str) and 0 < len(v) <= 80 and v.isprintable() for v in values)
            ):
                problems.append(f"{label}: 1 to {MAX_PICK_VALUES} values of up to 80 printable characters.")
        if kind == "number":
            low, high = column.get("min"), column.get("max")
            if not (_int(low, -_NUMBER_LIMIT, _NUMBER_LIMIT) and _int(high, -_NUMBER_LIMIT, _NUMBER_LIMIT)):
                problems.append(f"{label}: whole numbers for min and max.")
            elif low > high:
                problems.append(f"{label}: min must not be above max.")
        if kind == "text" and not _int(column.get("length"), 4, 32):
            problems.append(f"{label}: a length from 4 to 32.")
        if kind == "env" and not (isinstance(column.get("env"), str) and _ENV.match(column["env"])):
            problems.append(f"{label}: an environment name like PERF_FILL_PASSWORD.")
    if all(isinstance(c, dict) and c.get("kind") == "env" for c in columns):
        problems.append("Add at least one column that is not read from the environment.")
    return problems


def run_tag(value: str | None = None) -> str:
    """A short, file-safe tag of this run: the given value, else the CI run's number
    (GitHub Actions, Azure Pipelines, GitLab CI or Jenkins)."""
    raw = (
        value
        or os.environ.get("PERFAGENT_RUN_TAG")
        or os.environ.get("GITHUB_RUN_ID")
        or os.environ.get("BUILD_BUILDID")
        or os.environ.get("CI_PIPELINE_ID")
        or os.environ.get("BUILD_NUMBER")
    )
    return re.sub(r"[^A-Za-z0-9-]", "", raw or "")[:8] or "local"


def file_columns(spec: dict) -> list[str]:
    """The columns written to the file: every column except those read from the environment."""
    return [c["name"] for c in spec["columns"] if c["kind"] != "env"]


def env_columns(spec: dict) -> dict[str, str]:
    """Column name -> environment name, for the columns the script reads at run time."""
    return {c["name"]: c["env"] for c in spec["columns"] if c["kind"] == "env"}


def _cell(column: dict, rng: random.Random, n: int, tag: str) -> str:
    kind = column["kind"]
    if kind == "pattern":

        def token(match: re.Match) -> str:
            if match.group(1) == "run":
                return tag
            return str(n).zfill(int(match.group(2) or 0))

        return _TOKEN.sub(token, column["pattern"])
    if kind == "pick":
        return rng.choice(column["values"])
    if kind == "number":
        return str(rng.randint(column["min"], column["max"]))
    return "".join(rng.choices(TEXT_ALPHABET, k=column["length"]))


def iter_rows(spec: dict, tag: str):
    """Rows as lists of strings, file columns only, in column order."""
    seed, start = spec.get("seed", 1), spec.get("start", 1)
    columns = [c for c in spec["columns"] if c["kind"] != "env"]
    generators = [random.Random(f"{seed}:{c['name']}") for c in columns]
    for index in range(spec["rows"]):
        yield [_cell(columns[i], generators[i], start + index, tag) for i in range(len(columns))]


def generate_csv(spec: dict, tag: str = "local") -> str:
    """The rows as CSV text with a header. Raises ValueError for a spec that cannot be used."""
    problems = check_spec(spec)
    if problems:
        raise ValueError(" ".join(problems))
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(file_columns(spec))
    writer.writerows(iter_rows(spec, tag))
    return out.getvalue()


def test_paths(folder: str) -> tuple[str, str]:
    """(spec, output) for an exported test folder: data.spec.json, and the file name in test.json."""
    with open(os.path.join(folder, "test.json"), encoding="utf-8") as handle:
        name = (json.load(handle).get("data_file") or {}).get("filename") or ""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*\.csv", name) or ".." in name:
        raise ValueError(f"test.json in {folder} names no usable data file")
    return os.path.join(folder, "data.spec.json"), os.path.join(folder, name)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == "--test":
        try:
            args = list(test_paths(args[1]))
        except (OSError, ValueError) as error:
            print(f"make_data: {error}", file=sys.stderr)
            return 1
    tag = None
    if "--run" in args:
        at = args.index("--run")
        tag = args[at + 1] if at + 1 < len(args) else ""
        del args[at : at + 2]
    if len(args) != 2:
        print("usage: make_data.py SPEC.json OUT.csv [--run TAG] | make_data.py --test tests/NAME", file=sys.stderr)
        return 2
    try:
        with open(args[0], encoding="utf-8") as handle:
            spec = json.load(handle)
        text = generate_csv(spec, run_tag(tag))
    except (OSError, ValueError) as error:
        print(f"make_data: {error}", file=sys.stderr)
        return 1
    with open(args[1], "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    print(f"make_data: wrote {spec['rows']:,} rows to {args[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

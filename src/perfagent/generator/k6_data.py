"""Helpers for data-parameterized k6 scripts.

Turns ${field} placeholders in paths and bodies into k6 per-iteration references,
and builds the k6 SharedArray loader that reads the data file so each virtual user
picks a row. Pure string work — no LLM.
"""

from __future__ import annotations

import json
import re

_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def referenced_fields(model) -> set[str]:
    """All ${field} names referenced anywhere in the model's steps."""
    found: set[str] = set()
    for sc in model.scenarios:
        for st in sc.steps:
            found.update(_PLACEHOLDER.findall(st.path))
            found.update(_PLACEHOLDER.findall(json.dumps([st.headers, st.query_params])))
            if st.body_format == "raw":
                found.update(_PLACEHOLDER.findall(st.raw_body))
            elif st.body:
                found.update(_PLACEHOLDER.findall(json.dumps(st.body)))
    browser = getattr(model, "browser", None)
    for journey in browser.journeys if browser else []:
        for step in journey.steps:
            if step.kind == "fill":
                found.update(_PLACEHOLDER.findall(step.value))  # ${env:...} has a colon, so it never matches
                if step.value.startswith("${totp:") and not step.value.startswith("${totp:PERF_FILL_"):
                    found.add(step.value[7:-1])  # a TOTP seed column (F6)
    auth = getattr(model, "auth", None)
    if getattr(auth, "kind", "") == "sign_in":
        found.update(auth.columns())  # test accounts read their row (F6)
    return found


def path_to_k6_template(path: str) -> str:
    """`/product/${product_id}` -> JS template literal body `/product/${row.product_id}`.

    (k6 uses `row` as the per-iteration record; see the loader below.)
    """
    return _PLACEHOLDER.sub(lambda m: "${row." + m.group(1) + "}", path)


def body_to_k6_expr(body: dict | None) -> str:
    """Turn a body dict (possibly with ${field}) into a JS expression string.

    Produces valid JS where ${field} becomes row.field, e.g.
      {"username": "${username}", "n": 5}  ->  {"username": row.username, "n": 5}
    """
    if not body:
        return "{}"
    raw = json.dumps(body)
    # Replace ""${field}"" (a quoted placeholder) with row.field (unquoted JS ref).
    raw = re.sub(r'"\$\{([A-Za-z_][A-Za-z0-9_]*)\}"', r"row.\1", raw)

    # Replace any remaining inline ${field} inside a longer string with a template.
    # e.g. "user-${id}" -> `user-${row.id}`
    def _inline(m: re.Match) -> str:
        inner = _PLACEHOLDER.sub(lambda mm: "${row." + mm.group(1) + "}", m.group(1))
        return "`" + inner + "`"

    raw = re.sub(r'"([^"]*\$\{[A-Za-z_][A-Za-z0-9_]*\}[^"]*)"', _inline, raw)
    return raw


def uses_data(model) -> bool:
    return getattr(model, "data_file", None) is not None and bool(referenced_fields(model))


# A small CSV/TSV reader written into the script, so a test never downloads a parser
# while it runs (the machine running k6 may have no internet access). It follows the
# usual rules: the first line names the columns; quoted fields may hold the delimiter,
# line breaks and "" for a quote; CRLF line ends and a leading byte-order mark are
# accepted; blank lines are skipped; missing trailing fields read as ''.
CSV_PARSER = """function perfagentParseDelimited(text, delimiter) {
  if (text.charCodeAt(0) === 0xFEFF) text = text.slice(1);
  const rows = [];
  let row = [], field = '', quoted = false, started = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; } else { quoted = false; }
      } else { field += c; }
    } else if (c === '"' && field === '') {
      quoted = true; started = true;
    } else if (c === delimiter) {
      row.push(field); field = ''; started = true;
    } else if (c === '\\n' || c === '\\r') {
      if (c === '\\r' && text[i + 1] === '\\n') i++;
      if (started || field !== '' || row.length) { row.push(field); rows.push(row); }
      row = []; field = ''; started = false;
    } else {
      field += c; started = true;
    }
  }
  if (started || field !== '' || row.length) { row.push(field); rows.push(row); }
  const header = rows.shift() || [];
  return rows.map(function (values) {
    const out = {};
    header.forEach(function (name, j) { out[name] = values[j] === undefined ? '' : values[j]; });
    return out;
  });
}
"""


def _env_columns(data_file) -> str:
    """JS that adds generated env columns (F5) to every row from PERF_FILL_* values. The
    values are read when the test starts and are never written to the data file."""
    spec = getattr(data_file, "generator", None) or {}
    columns = {c["name"]: c["env"] for c in spec.get("columns", []) if c["kind"] == "env"}
    if not columns:
        return ""
    values = ", ".join(f"{json.dumps(name)}: __ENV.{env} || ''" for name, env in columns.items())
    return f".map(function (row) {{ return Object.assign(row, {{ {values} }}); }})"


def k6_data_loader(model) -> str:
    """The k6 SharedArray + per-iteration row picker, or '' if no data file."""
    if not uses_data(model):
        return ""
    df = model.data_file
    fmt = df.source_format
    file_path = json.dumps("./" + df.filename)
    if fmt in ("csv", "tsv"):
        delim = "\\t" if fmt == "tsv" else ","
        return (
            "import { SharedArray } from 'k6/data';\n\n"
            + CSV_PARSER
            + f"\nconst DATA = new SharedArray('data', function () {{\n"
            f"  return perfagentParseDelimited(open({file_path}), '{delim}'){_env_columns(df)};\n"
            "});\n"
        )
    if fmt == "txt":
        # one value per line -> rows of {value: ...}
        return (
            "import { SharedArray } from 'k6/data';\n\n"
            f"const DATA = new SharedArray('data', function () {{\n"
            f"  return open({file_path}).split('\\n').map(function (l) {{ return l.trim(); }})\n"
            "    .filter(function (l) { return l.length > 0; })\n"
            "    .map(function (v) { return { value: v }; });\n"
            "});\n"
        )
    # json / jsonl
    if fmt == "jsonl":
        return (
            "import { SharedArray } from 'k6/data';\n\n"
            f"const DATA = new SharedArray('data', function () {{\n"
            f"  return open({file_path}).split('\\n').filter(function (l) {{ return l.trim(); }})\n"
            "    .map(function (l) { return JSON.parse(l); });\n"
            "});\n"
        )
    return (
        "import { SharedArray } from 'k6/data';\n\n"
        f"const DATA = new SharedArray('data', function () {{\n"
        f"  return JSON.parse(open({file_path}));\n"
        "});\n"
    )


def k6_row_pick(row_mode: str = "random", scenario_index: int = 0, scenario_count: int = 1) -> str:
    """JS that picks the data row for one iteration of a journey.

      random      any row — rows can repeat (the long-standing default).
      sequential  rows in file order, shared by all virtual users of the journey,
                  starting again at the top when the file runs out.
      unique      every row is used at most once in the whole test. Journeys take
                  interleaved rows (journey 0: rows 0, n, 2n…; journey 1: rows 1,
                  n+1…) so two journeys never share a row. When the rows run out
                  the test is stopped with a clear message rather than reusing data.

    `exec.scenario.iterationInTest` is k6's counter of iterations of a scenario
    across ALL its virtual users, so no two iterations get the same number.
    """
    if row_mode == "sequential":
        return "  const row = DATA[exec.scenario.iterationInTest % DATA.length];"
    if row_mode == "unique":
        n, i = max(1, scenario_count), scenario_index
        return (
            f"  const _rowIndex = exec.scenario.iterationInTest * {n} + {i};\n"
            "  if (_rowIndex >= DATA.length) {\n"
            "    exec.test.abort('Data file exhausted: every one of its ' + DATA.length +\n"
            "      ' rows has been used once. Add rows, or let rows repeat.');\n"
            "  }\n"
            "  const row = DATA[_rowIndex];"
        )
    return "  const row = DATA[Math.floor(Math.random() * DATA.length)];"


def k6_user_row(row_mode: str = "random") -> str:
    """JS that picks a virtual user's own row for its once-per-user steps (a sign-in).

    `exec.vu.idInTest` numbers users across the whole test, so users on different
    machines or regions get different rows (`__VU` starts at 1 on every machine).
    In unique mode a user with no row left stops the test instead of reusing one.
    """
    if row_mode == "unique":
        return (
            "if (exec.vu.idInTest > DATA.length) {\n"
            "  exec.test.abort('Data file exhausted: it has ' + DATA.length + ' rows and user ' +\n"
            "    exec.vu.idInTest + ' needs its own. Add rows, or let rows repeat.');\n"
            "}\n"
            "const row = DATA.length ? DATA[exec.vu.idInTest - 1] : {};"
        )
    return "const row = DATA.length ? DATA[(exec.vu.idInTest - 1) % DATA.length] : {};"


def needs_exec_import(model) -> bool:
    """True when row selection needs k6's execution module."""
    if not uses_data(model):
        return False
    per_user = any(sc.user_steps for sc in model.scenarios)
    return per_user or model.data_file.row_mode in ("sequential", "unique")


EXEC_IMPORT = "import exec from 'k6/execution';"

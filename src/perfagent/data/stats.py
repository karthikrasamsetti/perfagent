"""How often each column's values repeat in a data file (F5).

Stored with the file, so readiness can say "email repeats 40 times" before a run that
needs every row to be different, without parsing a large file again.
"""

from __future__ import annotations

import json

MAX_DATA_BYTES = 25 * 1024 * 1024
MAX_DATA_ROWS = 100_000
_MAX_STAT_COLUMNS = 50


def column_stats(fields: list[str], rows: list[dict]) -> dict[str, dict[str, int]]:
    """{column: {"distinct": values seen, "repeats": rows that reuse a value}}."""
    stats = {}
    for field in fields[:_MAX_STAT_COLUMNS]:
        distinct = len({json.dumps(row.get(field), sort_keys=True, default=str) for row in rows})
        stats[field] = {"distinct": distinct, "repeats": len(rows) - distinct}
    return stats


def stats_json(fields: list[str], rows: list[dict]) -> str:
    return json.dumps(column_stats(fields, rows), separators=(",", ":"))


def row_limit_problem(row_count: int) -> str:
    """Why a file has too many rows, or ''."""
    if row_count > MAX_DATA_ROWS:
        return f"The file has {row_count:,} rows; the limit is {MAX_DATA_ROWS:,}. Split it, or make rows instead."
    return ""

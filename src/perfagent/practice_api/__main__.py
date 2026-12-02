"""Run the practice shop API.

    uv run python -m perfagent.practice_api [--port 8010] [--capacity 40]
"""

from __future__ import annotations

import argparse

import uvicorn

from perfagent.practice_api.app import STATE, app


def main() -> None:
    parser = argparse.ArgumentParser(description="PerfAgent practice shop API (local use only).")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument(
        "--capacity",
        type=int,
        default=STATE.settings.capacity,
        help="requests in flight before waiting time grows",
    )
    parser.add_argument("--token-seconds", type=int, default=STATE.settings.token_seconds)
    args = parser.parse_args()
    STATE.settings.capacity, STATE.settings.token_seconds = args.capacity, args.token_seconds
    print(
        f"Practice shop API on http://127.0.0.1:{args.port}"
        "  (spec: /openapi.json, accounts: /practice/users.csv)"
    )
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()

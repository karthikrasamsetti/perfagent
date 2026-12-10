"""Run the practice shop API.

uv run python -m perfagent.practice_api [--port 8010] [--capacity 40] [--grpc-port 8011]

With --grpc-port, the practice gRPC service runs beside the shop (needs: uv sync --group grpc).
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
    parser.add_argument("--grpc-port", type=int, default=0, help="also serve the practice gRPC service on this port")
    args = parser.parse_args()
    STATE.settings.capacity, STATE.settings.token_seconds = args.capacity, args.token_seconds
    print(f"Practice shop API on http://127.0.0.1:{args.port}  (spec: /openapi.json, accounts: /practice/users.csv)")
    grpc_server = None
    if args.grpc_port:
        from perfagent.practice_api.grpc_prices import METHOD, build_server

        try:
            grpc_server, bound = build_server(args.grpc_port)
        except ImportError:
            raise SystemExit("The practice gRPC service needs: uv sync --group grpc") from None
        grpc_server.start()
        print(f"Practice gRPC service on 127.0.0.1:{bound}  (method {METHOD}, reflection on)")
    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    finally:
        if grpc_server is not None:
            grpc_server.stop(grace=1)


if __name__ == "__main__":
    main()

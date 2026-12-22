"""Project tools for health checks, leaderboard dumps, and tests."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request


def backend_url() -> str:
    return os.environ.get("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")


def fetch(path: str) -> dict:
    url = backend_url() + path
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return json.loads(response.read().decode())
    except urllib.error.URLError as exc:
        raise SystemExit(f"Could not reach {url}: {exc}") from exc


def cmd_health(_: argparse.Namespace) -> int:
    data = fetch("/api/health")
    print(json.dumps(data, indent=2))
    return 0 if data.get("ok") else 1


def cmd_leaderboard(_: argparse.Namespace) -> int:
    data = fetch("/api/leaderboard")
    players = data.get("players") or []
    if not players:
        print("No players yet.")
        return 0
    print(f"{'RANK':<6}{'NAME':<26}{'STARS':<8}{'DAILY':<8}WEEKLY")
    for row in players:
        print(
            f"{row['rank']:<6}{row['name']:<26}{row['totalStars']:<8}{row['dailyStars']:<8}{row['weeklyStars']}"
        )
    return 0


def cmd_wait(args: argparse.Namespace) -> int:
    deadline = time.time() + args.timeout
    last_error = "not started"
    while time.time() < deadline:
        try:
            data = fetch("/api/health")
            if data.get("ok"):
                print("backend healthy")
                return 0
        except SystemExit as exc:
            last_error = str(exc)
        time.sleep(1)
    print(last_error, file=sys.stderr)
    return 1


def cmd_idle(_: argparse.Namespace) -> int:
    print("tools container ready", flush=True)
    while True:
        time.sleep(3600)


def cmd_pytest(args: argparse.Namespace) -> int:
    import pytest

    return pytest.main(args.pytest_args or ["-q"])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="echolines-tools")
    sub = parser.add_subparsers(dest="command", required=True)

    health = sub.add_parser("health", help="Check backend and Postgres health")
    health.set_defaults(func=cmd_health)

    board = sub.add_parser("leaderboard", help="Print the shared leaderboard")
    board.set_defaults(func=cmd_leaderboard)

    wait = sub.add_parser("wait", help="Wait until the backend is healthy")
    wait.add_argument("--timeout", type=int, default=60)
    wait.set_defaults(func=cmd_wait)

    idle = sub.add_parser("idle", help="Keep the tools container running")
    idle.set_defaults(func=cmd_idle)

    test = sub.add_parser("pytest", help="Run API tests")
    test.add_argument("pytest_args", nargs=argparse.REMAINDER)
    test.set_defaults(func=cmd_pytest)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

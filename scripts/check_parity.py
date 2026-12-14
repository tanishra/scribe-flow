"""Compare staging and production health, migration, and required env keys."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

REQUIRED_KEYS = {
    "ENVIRONMENT",
    "DATABASE_URL",
    "REDIS_URL",
    "SECRET_KEY",
    "ENCRYPTION_KEY",
    "PUBLIC_APP_URL",
    "PUBLIC_API_URL",
    "USE_DURABLE_JOBS",
    "USE_OBJECT_STORAGE",
    "LOG_JSON",
    "METRICS_ENABLED",
}


def load_env(path: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def compare_env(left: dict[str, str], right: dict[str, str]) -> list[str]:
    problems: list[str] = []
    for key in sorted(REQUIRED_KEYS):
        if key not in left:
            problems.append(f"left: missing {key}")
        if key not in right:
            problems.append(f"right: missing {key}")
    for key in ("USE_DURABLE_JOBS", "USE_OBJECT_STORAGE", "LOG_JSON"):
        if key in left and key in right and left[key] != right[key]:
            problems.append(
                f"{key} differs: {left[key]} != {right[key]}"
            )
    return problems


def fetch(url: str) -> dict:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Parity URLs must be absolute HTTP(S) URLs.")
    with urllib.request.urlopen(  # nosec B310 - scheme is validated above
        url.rstrip("/") + "/readyz",
        timeout=15,
    ) as response:
        return json.load(response)


def compare_ready(left: dict, right: dict) -> list[str]:
    problems: list[str] = []
    if left.get("status") != "ready":
        problems.append(f"left status is {left.get('status')}")
    if right.get("status") != "ready":
        problems.append(f"right status is {right.get('status')}")
    left_checks = left.get("checks") or {}
    right_checks = right.get("checks") or {}
    for key in ("database", "storage", "migration"):
        if left_checks.get(key) != right_checks.get(key):
            problems.append(
                f"{key} differs: {left_checks.get(key)} != {right_checks.get(key)}"
            )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--left-env")
    parser.add_argument("--right-env")
    parser.add_argument("--left-url")
    parser.add_argument("--right-url")
    args = parser.parse_args()

    problems: list[str] = []
    if args.left_env and args.right_env:
        problems.extend(
            compare_env(load_env(args.left_env), load_env(args.right_env))
        )
    if args.left_url and args.right_url:
        problems.extend(compare_ready(fetch(args.left_url), fetch(args.right_url)))

    if problems:
        for problem in problems:
            print(f"PARITY: {problem}", file=sys.stderr)
        return 1
    print("Parity check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

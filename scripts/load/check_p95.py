"""Fail a release if recorded load-test p95 exceeds the SLO."""

from __future__ import annotations

import argparse
import sys

API_P95_MS = 300.0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("p95_ms", type=float)
    parser.add_argument("--target-ms", type=float, default=API_P95_MS)
    args = parser.parse_args()
    if args.p95_ms > args.target_ms:
        print(
            f"Load test failed: p95 {args.p95_ms:.1f} ms > "
            f"{args.target_ms:.1f} ms",
            file=sys.stderr,
        )
        return 1
    print(f"Load test p95 {args.p95_ms:.1f} ms is within target.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

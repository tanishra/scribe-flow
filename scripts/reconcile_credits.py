"""Reconcile cached balances, ledger grants, transaction payments, and holds.

Usage:
    python scripts/reconcile_credits.py
    python scripts/reconcile_credits.py --json

Exit code 1 means a mismatch was found.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import get_session
from app.services.credit_service import reconcile_credits
from app.services.payment_service import reconcile_payments


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true", help="Print JSON only.")
    args = parser.parse_args()

    with next(get_session()) as session:
        mismatches = reconcile_credits(session) + reconcile_payments(session)

    if args.json:
        print(json.dumps(mismatches, indent=2, default=str))
    elif not mismatches:
        print("Credit reconciliation: OK (no mismatches).")
    else:
        print(f"Credit reconciliation: {len(mismatches)} mismatch(es).")
        for mismatch in mismatches:
            print(f"  - {mismatch}")

    raise SystemExit(1 if mismatches else 0)


if __name__ == "__main__":
    main()

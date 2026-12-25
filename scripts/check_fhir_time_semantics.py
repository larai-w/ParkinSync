#!/usr/bin/env python3
"""Print the scheduled-only time-slot report for the synthetic FHIR demo.

Usage:
    python scripts/check_fhir_time_semantics.py            # report, exit 0
    python scripts/check_fhir_time_semantics.py --strict   # exit 1 if any finding

See fhir/cards/time-semantics-card.md for what the report means.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fhir_time_semantics import check_files  # noqa: E402

DEFAULT_RECORD = ROOT / "fhir" / "synthetic_normalized_record.json"
DEFAULT_BUNDLE = ROOT / "fhir" / "generated" / "bundle-synthetic-transaction-bundle.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", type=Path, default=DEFAULT_RECORD)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--strict", action="store_true", help="exit 1 when findings exist")
    args = parser.parse_args()

    report = check_files(args.record, args.bundle)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if args.strict and report["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

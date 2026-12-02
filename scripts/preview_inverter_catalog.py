"""Offline diagnostic for a manually saved Soltech inverter category page.

Does not open a browser, contact the retailer or connect to PostgreSQL.
The output describes offers, not validated electrical specifications.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.inverter_catalog import CATEGORIES, MAX_BYTES, inspect_html, product_url


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--category", choices=CATEGORIES, required=True)
    args = parser.parse_args(argv)
    try:
        with args.html.open("rb") as handle:
            data = handle.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("HTML exceeds 20 MiB")
        report = inspect_html(data.decode("utf-8-sig"), args.category)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"INVERTER PREVIEW FAIL: {exc}\n")
    print(json.dumps(report, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

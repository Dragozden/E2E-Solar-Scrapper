"""Collect one known inverter detail page into an exclusive local HTML file."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scraper.inverter_catalog import product_url
from scraper.source_access import source_access
from scripts.collect_inverter_catalog import fetch, robots_policy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--confirm-source-permission", action="store_true")
    args = parser.parse_args()
    if not args.confirm_source_permission:
        parser.error("Confirm applicable source permissions")
    if product_url(args.url) != args.url:
        parser.error("Expected canonical product URL")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Choose a new file in an existing directory")
    with source_access() as conn:
        known = conn.execute("SELECT EXISTS(SELECT 1 FROM bronze.inverter_scrape_raw WHERE source_url=%s)",
                             (args.url,)).fetchone()
        if known != (True,):
            raise ValueError("URL is absent from inverter catalog")
        robots, delay = robots_policy(fetch("https://sklepsoltech.pl/robots.txt", robots=True), 10)
        if not robots.decision(args.url, detail=True)[0]:
            raise ValueError("Source policy disallows detail page")
        time.sleep(delay)
        if conn.execute("SELECT 1").fetchone() != (1,):
            raise ValueError("Source lock session unavailable")
        raw = fetch(args.url)
        fetched_at = datetime.now(timezone.utc).isoformat()
        if conn.execute("SELECT 1").fetchone() != (1,):
            raise ValueError("Source lock session lost")
    with args.output.open("xb") as file:
        file.write(raw)
    print(json.dumps({"source_url":args.url,"html_sha256":hashlib.sha256(raw).hexdigest(),
                      "fetched_at":fetched_at,"http_requests":2,"output":str(args.output)}))


if __name__ == "__main__":
    main()

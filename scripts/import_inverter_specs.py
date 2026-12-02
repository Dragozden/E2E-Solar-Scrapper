"""Offline HTML snapshot import. Collection time is unknown for local files."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bs4 import BeautifulSoup
from scraper.inverter_catalog import MAX_BYTES
from scraper.inverter_detail_specs import parse_inverter_scalars


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    with args.html.open("rb") as file:
        raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("HTML exceeds supported size")
    html = raw.decode("utf-8-sig")
    result = parse_inverter_scalars(html, args.url)
    heading = BeautifulSoup(html, "html.parser").find("h1")
    if heading is None:
        raise ValueError("Missing product heading")
    result["page_title"] = heading.get_text(" ", strip=True)
    digest = hashlib.sha256(raw).hexdigest()
    if not args.apply:
        print(json.dumps({"status":"PREVIEW", "html_sha256":digest, **result}, indent=2))
        return
    from scraper.load import get_connection
    with get_connection() as conn:
        known = conn.execute(
            "SELECT DISTINCT title FROM bronze.inverter_scrape_raw WHERE source_url=%s",
            (args.url,)).fetchall()
        if (result["page_title"],) not in known:
            raise ValueError("Product URL and heading do not match a known catalog observation")
        inserted = conn.execute("""
            INSERT INTO bronze.inverter_spec_snapshots
            (source_url, html_sha256, parser_version, html_bytes, parsed)
            VALUES (%s,%s,%s,%s,%s::jsonb)
            ON CONFLICT (source_url,html_sha256,parser_version) DO NOTHING RETURNING spec_id
        """, (args.url,digest,result["parser_version"],raw,json.dumps(result))).fetchone()
        saved = conn.execute("""
            SELECT spec_id, html_bytes, parsed FROM bronze.inverter_spec_snapshots
            WHERE source_url=%s AND html_sha256=%s AND parser_version=%s
        """, (args.url,digest,result["parser_version"])).fetchone()
        if saved is None or bytes(saved[1]) != raw or saved[2] != result:
            raise ValueError("Snapshot differs from stored content; transaction aborted")
    print(json.dumps({"status":"COMMITTED" if inserted else "NO_CHANGES",
                      "spec_id":saved[0],"html_sha256":digest,"issues":result["issues"]}))


if __name__ == "__main__":
    main()

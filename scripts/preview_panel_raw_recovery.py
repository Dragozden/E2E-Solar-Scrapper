"""Read-only audit of missing string inputs against latest saved HTML evidence."""
from pathlib import Path
import json
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scraper.panel_raw_recovery import FIELDS, VERSION, recover

SQL = """
SELECT q.overall_rank, q.source_url, q.spec_id, s.spec_hash, s.parser_version,
       q.isc_a, q.temperature_quality_status, q.electrical_limits_quality_status,
       q.temp_coeff_voc_pct_c, q.temp_coeff_pmax_pct_c, q.temp_coeff_isc_pct_c,
       q.max_system_voltage_v, q.max_series_fuse_a, q.model,
       s.attributes_raw
FROM gold.panel_technical_quality q
LEFT JOIN bronze.panel_spec_snapshots s ON s.spec_id=q.spec_id
WHERE q.is_stc_comparable AND NOT q.has_string_screening_inputs
ORDER BY q.pln_per_watt, q.source_url
"""


def report(rows):
    items = []
    counts = Counter()
    for row in rows:
        rank, url, spec_id, digest, parser, isc, temp_status, limits_status, *rest = row
        values, raw = dict(zip(FIELDS, rest[:6])), rest[6]
        missing = [f for f, v in values.items() if v is None or (f == "model" and not v.strip())]
        if raw is None and spec_id is None:
            raw = []
        found = recover(raw, missing, isc_a=isc)
        counts.update(v["status"] for v in found.values())
        # This is a coverage estimate, not an approval or a dbt status prediction.
        all_direct = bool(missing) and all(v["status"] == "DIRECT_CANDIDATE" for v in found.values())
        items.append(dict(overall_rank=rank, source_url=url, spec_id=spec_id, spec_hash=digest,
                          parser_version=parser, temperature_status=temp_status, limits_status=limits_status,
                          missing=missing, candidates=found, all_missing_direct=all_direct))
    return dict(policy=VERSION, database_write=False, http_requests=0,
                offers=len(items), field_counts=dict(counts),
                offers_all_missing_direct=sum(i["all_missing_direct"] for i in items), items=items)


def main():
    try:
        from scraper.load import get_connection
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(SQL)
                result = report(cur.fetchall())
        print(json.dumps(result, indent=2, ensure_ascii=True, default=str))
        return 0
    except Exception as exc:
        print(f"RAW RECOVERY ERROR: {type(exc).__name__}; check database and input shape", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Append-only replay of explicit missing HTML fields. Never downloads or approves PDFs."""
from __future__ import annotations

import argparse
from copy import deepcopy
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scraper.panel_raw_recovery import FIELDS, VERSION, recover

REPLAY_VERSION = 'panel-details-raw-recovery-v1'
PROVENANCE_KEY = '_raw_recovery'
SQL = """
SELECT q.source_url, q.spec_id, s.spec_hash, s.parser_version,
       s.fetched_at, s.page_title, s.attributes_raw, s.normalized_values,
       s.datasheet_urls, s.parse_issues, q.pdf_approval_id, q.isc_a,
       q.temperature_quality_status, q.electrical_limits_quality_status,
       q.temperature_issues, q.electrical_limits_issues, q.unknown_quality_issues,
       q.temp_coeff_voc_pct_c, q.temp_coeff_pmax_pct_c, q.temp_coeff_isc_pct_c,
       q.max_system_voltage_v, q.max_series_fuse_a, q.model
FROM gold.panel_technical_quality q
JOIN bronze.panel_spec_snapshots s ON s.spec_id = q.spec_id AND s.source_url = q.source_url
WHERE q.is_stc_comparable AND NOT q.has_string_screening_inputs
ORDER BY q.source_url
"""
COLS = ('source_url','spec_id','spec_hash','parser_version','fetched_at','page_title',
        'attributes_raw','normalized_values','datasheet_urls','parse_issues','pdf_approval_id',
        'isc_a','temperature_status','limits_status','temperature_issues','limits_issues',
        'unknown_issues', *FIELDS)
INSERT = """
INSERT INTO bronze.panel_spec_snapshots
(source_url, fetched_at, page_title, attributes_raw, normalized_values,
 datasheet_urls, parse_issues, spec_hash, parser_version)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
RETURNING spec_id
"""
VERIFY = """
SELECT spec_id, pdf_approval_id, is_stc_comparable, has_string_screening_inputs,
       temperature_quality_status, electrical_limits_quality_status,
       temp_coeff_voc_pct_c,temp_coeff_pmax_pct_c,temp_coeff_isc_pct_c,
       max_system_voltage_v,max_series_fuse_a,model
FROM gold.panel_technical_quality WHERE source_url = %s
"""


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'), default=str, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode('ascii')).hexdigest()


def prepare(row):
    """Return plan + new normalized JSON; only fill missing numeric fields."""
    vals = row['normalized_values']
    if not isinstance(vals, dict) or not isinstance(row['parse_issues'], list):
        raise ValueError('Invalid snapshot shape')
    if (row['unknown_issues'] != []
        or row['temperature_status'] not in ('PASS','INCOMPLETE')
        or row['limits_status'] not in ('PASS','INCOMPLETE')):
        return None
    missing = [f for f in FIELDS if row[f] is None or (f == 'model' and not row[f].strip())]
    results = recover(row['attributes_raw'], missing, isc_a=row['isc_a'])
    chosen = {}
    for f in FIELDS[:5]:
        if f not in results or results[f]['status'] != 'DIRECT_CANDIDATE':
            continue
        domain = 'temperature' if f in FIELDS[:3] else 'limits'
        if row[domain + '_status'] not in ('PASS','INCOMPLETE') or row[domain + '_issues'] != []:
            continue
        if vals.get(f) is not None:
            # Gold NULL may be malformed source data; do not replace it silently.
            continue
        chosen[f] = results[f]
    if not chosen:
        return None
    # Preserve previous recovery metadata as nested lineage, if present.
    updated = deepcopy(vals)
    previous = updated.pop(PROVENANCE_KEY, None)
    provenance = dict(policy=VERSION, parent_spec_id=row['spec_id'], parent_spec_hash=row['spec_hash'],
                      parent_parser_version=row['parser_version'], fields=chosen)
    if previous is not None:
        provenance['previous_recovery'] = previous
    for f, item in chosen.items():
        updated[f] = float(item['value'])
    # Decimal evidence stays exact as strings; actual numeric fields remain JSON numbers.
    updated[PROVENANCE_KEY] = json.loads(canonical(provenance))
    identity = dict(source_url=row['source_url'], fetched_at=row['fetched_at'], page_title=row['page_title'],
                    raw=row['attributes_raw'], normalized=updated, datasheets=row['datasheet_urls'],
                    issues=row['parse_issues'], parser_version=REPLAY_VERSION)
    plan = dict(source_url=row['source_url'], parent_spec_id=row['spec_id'], parent_spec_hash=row['spec_hash'],
                parent_parser_version=row['parser_version'], original_fetched_at=row['fetched_at'],
                pdf_approval_id=row['pdf_approval_id'], effective_isc_a=row['isc_a'], fields=chosen,
                expected_screening=bool(missing) and set(missing) == set(chosen), new_spec_hash=digest(identity))
    return json.loads(canonical(plan)), updated


def build_plan(rows):
    work = []
    for row in rows:
        result = prepare(row)
        if result is not None:
            work.append((row, *result))
    plan = dict(policy=REPLAY_VERSION, http_requests=0, offers=len(work),
                field_count=sum(len(p['fields']) for _,p,_ in work),
                expected_new_screening=sum(p['expected_screening'] for _,p,_ in work),
                items=[p for _,p,_ in work])
    return plan, work


def read_rows(cur):
    cur.execute(SQL)
    return [dict(zip(COLS, row, strict=True)) for row in cur.fetchall()]


def execute_replay(cur, expected):
    from psycopg.types.json import Jsonb
    from scraper.source_access import LOCK_KEY
    cur.execute('SET LOCAL lock_timeout = \'5s\'')
    cur.execute('SET LOCAL statement_timeout = \'30s\'')
    cur.execute('SELECT pg_try_advisory_xact_lock(%s,%s)', LOCK_KEY)
    if cur.fetchone() != (True,):
        raise RuntimeError('Source busy; stop and retry later')
    # Serialize with even non-cooperating snapshot and approval INSERTs.
    cur.execute('LOCK TABLE bronze.panel_spec_snapshots IN SHARE ROW EXCLUSIVE MODE')
    cur.execute('LOCK TABLE bronze.panel_pdf_approvals IN SHARE MODE')
    current, work = build_plan(read_rows(cur))
    if canonical(current) != canonical(expected):
        raise RuntimeError('Plan changed; regenerate and review a new plan')
    inserted = []
    for row, plan, updated in work:
        cur.execute(INSERT, (row['source_url'],row['fetched_at'],row['page_title'],Jsonb(row['attributes_raw']),
                            Jsonb(updated),Jsonb(row['datasheet_urls']),Jsonb(row['parse_issues']),
                            plan['new_spec_hash'],REPLAY_VERSION))
        new_id = cur.fetchone()[0]
        cur.execute(VERIFY, (row['source_url'],))
        verified = cur.fetchone()
        if (verified is None or verified[:3] != (new_id,row['pdf_approval_id'],True)
            or verified[3] is not plan['expected_screening']
            or any(status not in ('PASS','INCOMPLETE') for status in verified[4:6])):
            raise RuntimeError('Gold verification failed; all inserts rolled back')
        values = dict(zip(FIELDS, verified[6:], strict=True))
        if any(values[f] is None or Decimal(str(values[f])) != Decimal(str(x['value']))
               for f,x in plan['fields'].items()):
            raise RuntimeError('Recovered field verification failed; all inserts rolled back')
        inserted.append(dict(source_url=row['source_url'],parent_spec_id=row['spec_id'],new_spec_id=new_id,
                             screening=verified[3],fields=list(plan['fields'])))
    return inserted


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument('--plan', type=Path, help='Create new UTF-8 plan file; read-only DB')
    modes.add_argument('--apply', type=Path, help='Recompute and apply reviewed plan atomically')
    args = p.parse_args(argv)
    try:
        from scraper.load import get_connection
        if args.plan:
            with get_connection() as conn, conn.cursor() as cur:
                cur.execute('SET TRANSACTION READ ONLY')
                plan, _ = build_plan(read_rows(cur))
            with args.plan.open('x', encoding='utf-8') as f:
                json.dump(plan,f,indent=2,ensure_ascii=True)
            print(canonical({k:v for k,v in plan.items() if k != 'items'}))
        else:
            expected = json.loads(args.apply.read_text(encoding='utf-8-sig'))
            with get_connection() as conn, conn.cursor() as cur:
                inserted = execute_replay(cur, expected)
            print(canonical(dict(status='COMMITTED', snapshots=len(inserted), items=inserted)))
        return 0
    except Exception as exc:
        # Never expose a DSN or raw database exception.
        if isinstance(exc, RuntimeError):
            print(f'REPLAY ERROR: {exc}',file=sys.stderr)
        else:
            print(f'REPLAY ERROR: {type(exc).__name__}; check DB, plan and file path',file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

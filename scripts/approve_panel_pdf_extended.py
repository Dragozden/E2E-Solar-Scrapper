"""Pilot: manually confirm missing extended parameters from a previously approved PDF."""
from __future__ import annotations
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scraper.panel_pdf_extended import FIELDS, RANGES, inspect_pdf

METHOD = 'local_pdf_extended_manual_v1'


def prepare(row, report, *, model, power, digest):
    if row['model'] != model or row['catalog_power_w'] != power:
        raise ValueError('Model/power mismatch')
    if not row['approved_stc_provenance_pass'] or not row['is_stc_comparable'] or not row['spec_id']:
        raise ValueError('Existing STC approval and current HTML snapshot required')
    if row['pdf_sha256'] != digest or report['pdf_sha256'] != digest:
        raise ValueError('PDF hash mismatch')
    if report['pages_examined'] != [row['pdf_page']] or report['pages_without_text']:
        raise ValueError('Expected approved STC page with readable text')
    if row['temperature_quality_status'] not in ('PASS','INCOMPLETE') or row['electrical_limits_quality_status'] not in ('PASS','INCOMPLETE'):
        raise ValueError('Unresolved domain issues require separate review')
    fields = {}
    for field in FIELDS:
        candidate = report['fields'][field]
        if candidate['status'] != 'CANDIDATE_ONLY' or not candidate['evidence']:
            raise ValueError('Pilot requires five unambiguous fields: ' + field)
        value = Decimal(candidate['value'])
        if not value.is_finite() or value != value.quantize(Decimal('0.0001')):
            raise ValueError('Invalid precision: ' + field)
        low, high = map(Decimal, RANGES[field])
        if not low <= value <= high or (field in FIELDS[:2] and value == 0):
            raise ValueError('Value outside policy: ' + field)
        if field == 'max_series_fuse_a' and value < row['isc_a']:
            raise ValueError('Fuse below STC Isc')
        if row[field] is None:
            fields[field] = value
        elif Decimal(str(row[field])) != value:
            raise ValueError('Existing value conflicts with PDF: ' + field)
    return fields


def fetch(cur, approval_id):
    cur.execute('SELECT * FROM gold.panel_technical_quality WHERE pdf_approval_id = %s', (approval_id,))
    rows = cur.fetchall()
    if len(rows) != 1:
        raise ValueError('Expected exactly one current offer for approval')
    return dict(zip([d.name for d in cur.description], rows[0]))


def process(cur, args, *, write=False):
    row = fetch(cur, args.stc_approval_id)
    report = inspect_pdf(args.pdf, page=row['pdf_page'], isc_a=row['isc_a'])
    fields = prepare(row, report, model=args.model, power=args.power, digest=args.sha256)
    result = {'status': 'PREVIEW_ONLY', 'source_url': row['source_url'], 'stc_approval_id': args.stc_approval_id,
              'parent_spec_id': row['spec_id'], 'pdf_sha256': args.sha256, 'pdf_page': row['pdf_page'],
              'fields': {k: str(v) for k,v in fields.items()}, 'evidence': report['fields'], 'http_requests': 0}
    if not fields:
        result['status'] = 'NO_CHANGES'
        return result
    if not write:
        return result
    from psycopg.types.json import Jsonb
    cur.execute('''INSERT INTO bronze.panel_pdf_extended_approvals
        (stc_approval_id,parent_spec_id,pdf_sha256,pdf_page,temp_coeff_voc_pct_c,
         temp_coeff_pmax_pct_c,temp_coeff_isc_pct_c,max_system_voltage_v,max_series_fuse_a,evidence,approval_method)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING extended_approval_id''',
        (args.stc_approval_id,row['spec_id'],args.sha256,row['pdf_page'],
         *(fields.get(f) for f in FIELDS), Jsonb({'report':report,'confirmed_model':args.model,
          'confirmed_power_w':args.power,'visual_confirmation':True}),METHOD))
    approval = cur.fetchone()[0]
    after = fetch(cur,args.stc_approval_id)
    if after['extended_approval_id'] != approval or not after['has_string_screening_inputs'] or not after['is_stc_comparable'] or any(after[k] != v for k,v in fields.items()):
        raise RuntimeError('Gold validation failed; rolling back')
    result.update(status='COMMITTED', extended_approval_id=approval, screening=True)
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pdf', required=True,type=Path)
    p.add_argument('--stc-approval-id',required=True,type=int)
    p.add_argument('--model',required=True)
    p.add_argument('--power',required=True,type=int)
    p.add_argument('--sha256',required=True)
    p.add_argument('--confirm-visual',action='store_true')
    p.add_argument('--approve',action='store_true')
    args = p.parse_args(argv)
    if args.approve and not args.confirm_visual:
        p.error('--approve requires --confirm-visual (exact model, variant and all five fields)')
    try:
        if args.approve:
            from scraper.source_access import source_access
            with source_access() as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        result = process(cur,args,write=True)
        else:
            from scraper.load import get_connection
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute('SET TRANSACTION READ ONLY')
                    result = process(cur,args)
    except ValueError as exc:
        print(f'EXTENDED APPROVAL FAIL: {exc}',file=sys.stderr)
        return 1
    except Exception as exc:
        print(f'EXTENDED APPROVAL FAIL: {type(exc).__name__}',file=sys.stderr)
        return 1
    print(json.dumps(result,ensure_ascii=True,indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

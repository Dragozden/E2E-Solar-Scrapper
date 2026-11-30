"""Manual, local PDF completion for an existing STC PASS HTML snapshot."""
from __future__ import annotations
import argparse
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scraper.panel_pdf_extended import FIELDS, RANGES, inspect_pdf
from scraper.panel_pdf_extended_visual import read_review, corroborate_existing_units

METHOD = 'local_pdf_extended_html_manual_v1'
PDF_RE = re.compile(r'https://sklepsoltech[.]pl/pl/p/file/[^/?#]+/[^/?#]+[.]pdf')
PRODUCT_RE = re.compile(r'https://sklepsoltech[.]pl/pl/p/[^/?#]+/[0-9]+/?')


def prepare(row, report, args):
    if (not PRODUCT_RE.fullmatch(args.source_url) or row['source_url'] != args.source_url
            or not args.model.strip() or row['model'] != args.model
            or row['catalog_power_w'] != args.power or not 100 <= args.power <= 900):
        raise ValueError('Exact current product model and power required')
    if (row['technical_source'] != 'HTML' or row['pdf_approval_id'] is not None
            or row['is_stc_comparable'] is not True or not row['spec_id']):
        raise ValueError('Current HTML STC PASS snapshot required')
    if not PDF_RE.fullmatch(args.pdf_url) or not isinstance(row['datasheet_urls'], list) or args.pdf_url not in row['datasheet_urls']:
        raise ValueError('PDF URL must be linked by the current snapshot')
    if not re.fullmatch('[a-f0-9]{64}', args.sha256) or report['pdf_sha256'] != args.sha256:
        raise ValueError('PDF hash mismatch')
    if not 1 <= args.page <= 20 or report['pages_examined'] != [args.page] or report['pages_without_text']:
        raise ValueError('One readable reviewed page required')
    if any(row[k] not in ('PASS', 'INCOMPLETE') for k in ('temperature_quality_status', 'electrical_limits_quality_status')):
        raise ValueError('Unresolved domain issues require separate review')
    fields = {}
    for field in FIELDS:
        c = report['fields'][field]
        if c['status'] != 'CANDIDATE_ONLY':
            if row[field] is None or c['status'] != 'NO_EVIDENCE':
                raise ValueError('Missing or ambiguous field: ' + field)
            continue
        if not c['evidence'] or any(e['page'] != args.page for e in c['evidence']):
            raise ValueError('Missing page evidence: ' + field)
        value = Decimal(c['value'])
        if not value.is_finite() or value != value.quantize(Decimal('0.0001')):
            raise ValueError('Invalid precision: ' + field)
        lo, hi = map(Decimal, RANGES[field])
        if not lo <= value <= hi or (field in FIELDS[:2] and value == 0):
            raise ValueError('Value outside policy: ' + field)
        if field == 'max_series_fuse_a' and value < row['isc_a']:
            raise ValueError('Fuse below STC Isc')
        if row[field] is None:
            fields[field] = value
        elif Decimal(str(row[field])) != value:
            raise ValueError('Existing value conflicts with PDF: ' + field)
    return fields


def fetch(cur, url):
    cur.execute('SELECT * FROM gold.panel_technical_quality WHERE source_url = %s', (url,))
    rows = cur.fetchall()
    if len(rows) != 1:
        raise ValueError('Expected exactly one current offer')
    return dict(zip([d.name for d in cur.description], rows[0]))


def process(cur, args, *, write=False):
    row = fetch(cur, args.source_url)
    report = inspect_pdf(args.pdf, page=args.page, isc_a=row['isc_a'])
    review_path = getattr(args, 'visual_review', None)
    if review_path is not None:
        report = corroborate_existing_units(row, report, args, read_review(review_path))
    fields = prepare(row, report, args)
    result = dict(status='PREVIEW_ONLY', source_url=args.source_url, parent_spec_id=row['spec_id'],
                  model=args.model, power_w=args.power, pdf_url=args.pdf_url, pdf_sha256=args.sha256,
                  pdf_page=args.page, fields={k:str(v) for k,v in fields.items()}, evidence=report['fields'],
                  http_requests=0)
    if not fields:
        result['status'] = 'NO_CHANGES'
        return result
    if not write:
        return result
    from psycopg.types.json import Jsonb
    cur.execute('''INSERT INTO bronze.panel_pdf_extended_approvals
        (parent_spec_id,pdf_sha256,pdf_page,temp_coeff_voc_pct_c,temp_coeff_pmax_pct_c,
         temp_coeff_isc_pct_c,max_system_voltage_v,max_series_fuse_a,evidence,approval_method,
         html_source_url,html_model,html_power_w,html_pdf_url)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING extended_approval_id''',
        (row['spec_id'],args.sha256,args.page,*(fields.get(f) for f in FIELDS),
         Jsonb({'report':report,'confirmed_model':args.model,'confirmed_power_w':args.power,
                'confirmed_pdf_url':args.pdf_url,'visual_confirmation':True}),METHOD,
         args.source_url,args.model,args.power,args.pdf_url))
    approval = cur.fetchone()[0]
    after = fetch(cur, args.source_url)
    if (after['extended_approval_id'] != approval or after['spec_id'] != row['spec_id']
            or not after['has_string_screening_inputs'] or not after['is_stc_comparable']
            or any(after[k] != v for k,v in fields.items())):
        raise RuntimeError('Gold validation failed; rolling back')
    result.update(status='COMMITTED',extended_approval_id=approval,screening=True)
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('source-url','pdf-url','model','sha256'):
        p.add_argument('--'+name,required=True)
    p.add_argument('--pdf',required=True,type=Path)
    p.add_argument('--power',required=True,type=int)
    p.add_argument('--page',required=True,type=int)
    p.add_argument('--visual-review',type=Path, help='Explicit unit-only review of existing temperature fields')
    p.add_argument('--confirm-visual',action='store_true')
    p.add_argument('--approve',action='store_true')
    args = p.parse_args(argv)
    if args.approve and not args.confirm_visual:
        p.error('--approve requires visual confirmation of exact variant, document origin and values')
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
        print(f'EXTENDED HTML APPROVAL FAIL: {exc}',file=sys.stderr)
        return 1
    except Exception as exc:
        print(f'EXTENDED HTML APPROVAL FAIL: {type(exc).__name__}',file=sys.stderr)
        return 1
    print(json.dumps(result,ensure_ascii=True,indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

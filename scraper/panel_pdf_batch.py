"""Read-only multi-method PDF diagnostics; reports are never approval inputs."""
from __future__ import annotations
from decimal import Decimal
from pathlib import Path
import hashlib
import io
import re
from scraper.panel_pdf_extended import FIELDS, MAX_BYTES, MAX_PAGES, inspect_lines

VERSION = 'pdf-batch-diagnostics-v1'
MAX_JOBS = 25
MAX_REGIONS = 4
# Narrow, explicit translated aliases; only used by diagnostic layout method.
ALIASES = ((r'Maksymalne napięcie układu', 'Maksymalne napięcie systemowe'),
           (r'Maksymalny prąd nominalny bezpiecznika dla\s*\n\s*połączenia szeregowego', 'Maksymalny bezpiecznik szeregowy'),
           (r'Maksymalne napięcie systemowe\s*\n\s*(?=\d)', 'Maksymalne napięcie systemowe '))


def layout_text(text):
    for pattern, replacement in ALIASES:
        text = re.sub(pattern, replacement, text, flags=re.I)
    return text


def reconcile(methods):
    """Keep every method's evidence. Never turn a blocked text row into approval."""
    out = {}
    for field in FIELDS:
        candidates = {name: result[field]['value'] for name, result in methods.items()
                      if result[field]['status'] == 'CANDIDATE_ONLY'}
        review = [name for name, result in methods.items() if result[field]['status'] == 'REVIEW_REQUIRED']
        values = {Decimal(v) for v in candidates.values()}
        if len(values) > 1:
            status = 'CONFLICT'
        elif review:
            status = 'REVIEW_REQUIRED'
        elif values:
            status = 'DIAGNOSTIC_CANDIDATE'
        else:
            status = 'NO_EVIDENCE'
        out[field] = dict(status=status, value=str(next(iter(values))) if status == 'DIAGNOSTIC_CANDIDATE' else None,
                          candidates=candidates, review_methods=review)
    return out


def crop_box(page, box):
    if (not isinstance(box, list) or len(box) != 4 or any(type(x) not in (int,float) or not 0 <= x <= 1 for x in box)
            or not box[0] < box[2] or not box[1] < box[3]):
        raise ValueError('Invalid normalized region')
    x0, top, x1, bottom = page.bbox
    return (x0 + box[0]*(x1-x0), top + box[1]*(bottom-top),
            x0 + box[2]*(x1-x0), top + box[3]*(bottom-top))


def inspect_document(path, *, page=None, regions=(), isc_a=None, expected_hash=None):
    with Path(path).open('rb') as fp:
        data = fp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or not data.startswith(b'%PDF-'):
        raise ValueError('Invalid or oversized PDF')
    digest = hashlib.sha256(data).hexdigest()
    if expected_hash is not None and digest != expected_hash:
        raise ValueError('PDF hash mismatch')
    if len(regions) > MAX_REGIONS:
        raise ValueError('Too many regions')
    import pdfplumber
    standard, alternate, crops, metadata = [], [], [], []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if not 1 <= len(pdf.pages) <= MAX_PAGES or (page is not None and (type(page) is not int or not 1 <= page <= len(pdf.pages))):
            raise ValueError('Invalid page selection')
        if regions and page is None:
            raise ValueError('Regions require a single page')
        for i, p in enumerate(pdf.pages, 1):
            if page is not None and i != page:
                continue
            text = p.extract_text() or ''
            standard.append((i,text))
            alt = p.extract_text(x_tolerance=1, y_tolerance=1) or ''
            alternate.append((i,layout_text(alt)))
            metadata.append(dict(page=i, text_chars=len(text.strip()), image_count=len(p.images)))
            for box in regions:
                region = p.crop(crop_box(p,box))
                raw = region.extract_text(x_tolerance=1,y_tolerance=1) or ''
                crops.append(dict(page=i, bbox=box, raw_text=raw,
                                  fields=inspect_lines([(i,layout_text(raw))],isc_a=isc_a)))
    methods = {'standard':inspect_lines(standard,isc_a=isc_a),
               'tight_layout':inspect_lines(alternate,isc_a=isc_a)}
    for i, crop in enumerate(crops):
        methods[f'region_{i+1}'] = crop['fields']
    # Alternate methods are diagnostic: a false-positive or failed row in any method stays under review.
    fields = reconcile(methods)
    return dict(policy=VERSION,pdf_sha256=digest,pages=metadata,methods=methods,regions=crops,fields=fields,
                ocr_review_suggested=any(f['status'] != 'DIAGNOSTIC_CANDIDATE' for f in fields.values()) and any(p['image_count'] for p in metadata),
                model_verified=False,database_write=False,http_requests=0)


def safe_pdf(root, name):
    if not isinstance(name,str) or not name or Path(name).name != name or '/' in name or '\\' in name or ':' in name or not name.lower().endswith('.pdf'):
        raise ValueError('Use a PDF filename only')
    p = Path(root) / name
    if p.is_symlink() or p.resolve().parent != Path(root).resolve():
        raise ValueError('Unsafe PDF path')
    return p


def batch(plan, manifest, root, *, inspector=inspect_document):
    if not isinstance(plan,dict) or plan.get('policy') != 'pdf-extended-preview-v1' or plan.get('database_write') is not False:
        raise ValueError('Expected gap plan')
    if not isinstance(manifest,dict) or manifest.get('version') != 1 or not isinstance(manifest.get('jobs'),list) or len(manifest['jobs']) > MAX_JOBS:
        raise ValueError('Invalid manifest')
    items = {i['source_url']:i for i in plan['items']}
    seen = set(); reports=[]
    for job in manifest['jobs']:
        if not isinstance(job,dict):
            raise ValueError('Invalid job')
        url=job.get('source_url'); pdf_url=job.get('pdf_url'); item=items.get(url)
        key=(url,pdf_url)
        if key in seen:
            raise ValueError('Duplicate document job')
        seen.add(key)
        record=dict(source_url=url,pdf_url=pdf_url,file=job.get('file'),status='NOT_IN_CURRENT_GAPS')
        if item is None:
            reports.append(record);continue
        record.update(model=item['model'],power_w=item['power_w'],missing_fields=item['missing_fields'])
        if (pdf_url not in item['linked_pdf_urls'] or not isinstance(pdf_url,str) or not re.fullmatch(r'https://sklepsoltech[.]pl/pl/p/file/[^/?#]+/[^/?#]+[.]pdf',pdf_url)):
            record['status']='UNLINKED_DOCUMENT';reports.append(record);continue
        try:
            p=safe_pdf(root,job.get('file'))
            if not p.is_file():
                record['status']='MISSING_LOCAL_FILE';reports.append(record);continue
            report=inspector(p,page=job.get('page'),regions=job.get('regions',[]),expected_hash=job.get('sha256'))
            record['report']=report
            missing=item['missing_fields']
            recovered=[f for f in missing if f in report['fields'] and report['fields'][f]['status']=='DIAGNOSTIC_CANDIDATE']
            record['candidate_missing_fields']=recovered
            record['status']='ALL_MISSING_VALUES_FOUND_REVIEW' if missing and len(recovered)==len(missing) and all(f['status'] not in ('CONFLICT','REVIEW_REQUIRED') for f in report['fields'].values()) else 'MANUAL_REVIEW'
        except (ValueError,OSError) as exc:
            record.update(status='ERROR',error=str(exc))
        except Exception as exc:
            record.update(status='ERROR',error=type(exc).__name__)
        reports.append(record)
    return dict(policy=VERSION,database_write=False,http_requests=0,model_verified=False,items=reports,
                counts={s:sum(r['status']==s for r in reports) for s in sorted({r['status'] for r in reports})})

"""Local PDF inspection or read-only gap plan; no downloads or approvals."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scraper.panel_pdf_extended import FIELDS, VERSION, inspect_pdf
from scraper.panel_detail_specs import is_allowed_detail_url
import re


def trusted_pdf(url):
    return isinstance(url, str) and bool(re.fullmatch(r'https://sklepsoltech[.]pl/pl/p/file/[^/?#]+/[^/?#]+[.]pdf', url))


def read_job(folder):
    with (folder / 'job.json').open('rb') as fp:
        raw = fp.read(128*1024+1)
    if len(raw) > 128*1024:
        raise ValueError('Job too large')
    job = json.loads(raw)
    if not isinstance(job, dict) or not is_allowed_detail_url(job.get('source_url','')) or not trusted_pdf(job.get('pdf_url')):
        raise ValueError('Untrusted job URLs')
    if type(job.get('power_w')) is not int or not 100 <= job['power_w'] <= 900 or not isinstance(job.get('model'), str) or not job['model'].strip():
        raise ValueError('Invalid job model/power')
    return job


def load_gaps():
    from scraper.load import get_connection
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('SET TRANSACTION READ ONLY')
            cur.execute('''SELECT overall_rank, source_url, title, model, catalog_power_w,
                isc_a, datasheet_urls, pdf_source_url, temp_coeff_voc_pct_c,
                temp_coeff_pmax_pct_c, temp_coeff_isc_pct_c, max_system_voltage_v, max_series_fuse_a
                FROM gold.panel_technical_quality
                WHERE is_stc_comparable AND NOT has_string_screening_inputs
                ORDER BY overall_rank''')
            columns = [d.name for d in cur.description]
            return [dict(zip(columns,row)) for row in cur.fetchall()]


def gap_plan(rows, root=None):
    # Match local job metadata to the current source URL and linked PDF URL, not filename/model similarity.
    jobs, errors = {}, []
    if root is not None:
        for folder in sorted(root.iterdir()):
            if not folder.is_dir() or not (folder/'job.json').is_file():
                continue
            try:
                job = read_job(folder)
                if (folder/'document.pdf').is_file():
                    jobs.setdefault(job['source_url'], []).append((folder, job))
            except (OSError, ValueError, TypeError, AttributeError):
                errors.append(folder.name)
    items = []
    for row in rows:
        missing = [f for f in FIELDS if row[f] is None]
        if not str(row.get('model') or '').strip():
            missing.append('model')
        urls = sorted({u for u in (row['datasheet_urls'] if isinstance(row['datasheet_urls'],list) else []) + [row['pdf_source_url']] if trusted_pdf(u)})
        matches = [(folder, job) for folder, job in jobs.get(row['source_url'], [])
                   if job['pdf_url'] in urls and job['power_w'] == row['catalog_power_w']]
        items.append({'rank':row['overall_rank'], 'source_url':row['source_url'], 'model':row['model'],
                      'power_w':row['catalog_power_w'], 'missing_fields':missing,
                      'linked_pdf_urls':urls,
                      'local_matches':[{'folder':str(folder), 'pdf_url':job['pdf_url'], 'job_model':job['model']} for folder,job in matches],
                      'state':'LOCAL_PDF_REVIEW' if matches else 'LINKED_PDF_NOT_LOCAL' if urls else 'NO_LINKED_PDF'})
    return {'policy':VERSION,'offers':len(items),'items':items,'invalid_job_folders':errors,
            'database_write':False,'http_requests':0}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--plan', action='store_true')
    mode.add_argument('--folder',type=Path)
    mode.add_argument('--pdf',type=Path)
    p.add_argument('--queue-root',type=Path)
    p.add_argument('--page',type=int)
    p.add_argument('--model')
    p.add_argument('--power',type=int)
    a = p.parse_args(argv)
    if a.plan:
        if a.page is not None or a.model is not None or a.power is not None:
            p.error('Page/model/power only for local inspection')
        report = gap_plan(load_gaps(), a.queue_root)
    elif a.folder:
        if a.model is not None or a.power is not None or a.queue_root is not None:
            p.error('Folder uses job metadata; no overrides')
        job = read_job(a.folder)
        report = inspect_pdf(a.folder/'document.pdf',page=a.page)
        report.update(requested_model=job['model'],requested_power_w=job['power_w'],source_url=job['source_url'],pdf_url=job['pdf_url'])
    else:
        if not a.model or not a.model.strip() or a.power is None or not 100 <= a.power <= 900 or a.queue_root is not None:
            p.error('--pdf requires --model and --power 100..900')
        report = inspect_pdf(a.pdf,page=a.page)
        report.update(requested_model=a.model,requested_power_w=a.power,source_url=None,pdf_url=None)
    print(json.dumps(report,ensure_ascii=True,indent=2,default=str))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

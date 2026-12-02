"""Validate a local collector report before appending observations atomically."""
from __future__ import annotations
from datetime import datetime
import hashlib
import json
import re
from pathlib import Path
from scraper.inverter_catalog import CATEGORIES, page_url, product_url, reconcile_pages

MAX_REPORT = 32 * 1024 * 1024
HEX = re.compile(r'[0-9a-f]{64}')
ITEM_FIELDS = {'product_id','source_url','title','producer_text','currency','price_text',
               'title_type_hint','observed_category','availability_hint','flags'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, 'Duplicate JSON key')
        result[key] = value
    return result


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False)


def read_report_file(path):
    with Path(path).open('rb') as f:
        data = f.read(MAX_REPORT + 1)
    require(len(data) <= MAX_REPORT, 'Report too large')
    return json.loads(data.decode('utf-8-sig'), object_pairs_hook=pairs), hashlib.sha256(data).hexdigest()


def read_report(path):
    report, _ = read_report_file(path)
    return report


def validate(report, *, source_path=None):
    if isinstance(report, dict) and report.get("artifact_type") == "inverter_catalog_review_subset":
        require(source_path is not None, "A reviewed subset requires --source-report")
        return validate_subset(report, source_path)
    require(source_path is None, "--source-report is for a reviewed subset")
    return _validate_collection(report)


def _validate_collection(report, *, excluded_from_title_check=()):
    require(isinstance(report,dict), 'Report object required')
    require(report.get('policy') == 'inverter-catalog-collection-v1', 'Unsupported report policy')
    mode = report.get('mode')
    require(mode in ('LIVE_PREVIEW','OFFLINE_PREVIEW') and report.get('database_write') is False, 'Collector preview required')
    ts = datetime.fromisoformat(report['generated_at'])
    require(ts.tzinfo is not None and ts.utcoffset() is not None, 'Timezone required')
    cats = report['requested_categories']
    require(isinstance(cats,list) and 1 <= len(cats) <= 3 and all(c in CATEGORIES for c in cats) and len(set(cats)) == len(cats), 'Invalid categories')
    pages = report['pages']
    require(isinstance(pages,list) and 1 <= len(pages) <= 150, 'Invalid page count')
    by_cat = {c:[] for c in cats}
    for p in pages:
        require(isinstance(p,dict) and p.get('category') in cats, 'Unexpected category')
        by_cat[p['category']].append(p)
    complete = {}
    rows = []
    for c, group in by_cat.items():
        require(1 <= len(group) <= 50, 'Missing or excessive category pages')
        seen = set()
        for number, p in enumerate(group,1):
            require(type(p['page']) is int and p['page']==number and p['url']==page_url(c,number), 'Page identity or sequence mismatch')
            require(isinstance(p['html_sha256'],str) and HEX.fullmatch(p['html_sha256']), 'Invalid page hash')
            require(p['next_url'] in (None,page_url(c,number+1)), 'Invalid next URL')
            require(number==len(group) or p['next_url'] is not None, 'Pages after terminal page')
            require(isinstance(p['items'],list) and 1 <= len(p['items']) <= 1000, 'Invalid page items')
            for x in p['items']:
                require(isinstance(x,dict) and set(x)==ITEM_FIELDS, 'Invalid observation fields')
                k=x['product_id']
                require(isinstance(k,str) and re.fullmatch(r'[1-9][0-9]{0,11}',k) and k not in seen, 'Invalid or repeated product identity')
                seen.add(k)
                u=x['source_url']
                require(isinstance(u,str) and product_url(u)==u and u.rsplit('/',1)[-1]==k, 'Product URL mismatch')
                require(x['observed_category']==c, 'Observation category mismatch')
                for key in ('title','price_text','producer_text','currency'):
                    v=x[key]
                    require((v is None and key in ('producer_text','currency')) or (isinstance(v,str) and len(v)<=4096 and '\x00' not in v), 'Invalid observation text')
                require(bool(x['title'].strip()), 'Empty title')
                require(x['title_type_hint'] in (*CATEGORIES,None), 'Invalid type hint')
                require(x['availability_hint'] in ('UNKNOWN','BUYABLE_HINT','NOT_BUYABLE_HINT','NOTIFIER_PRESENT'), 'Invalid availability')
                require(isinstance(x['flags'],list) and all(isinstance(f,str) and len(f)<=100 and '\x00' not in f for f in x['flags']), 'Invalid flags')
                require(x['availability_hint']!='UNKNOWN' or 'REVIEW_AVAILABILITY' in x['flags'], 'Unknown availability missing review flag')
                rows.append((p,x))
        if c not in excluded_from_title_check and not any(
            re.match(r"^(?:falownik|inwerter)\b", item["title"].strip(), re.IGNORECASE)
            for page in group for item in page["items"]
        ):
            raise ValueError(f"{c}: no inverter titles in category; manual review required")
        complete[c]=group[-1]['next_url'] is None
    require(canonical(report['category_complete'])==canonical(complete) and report['complete'] is all(complete.values()), 'Completeness mismatch')
    require(type(report['http_requests']) is int and report['http_requests']==(len(pages)+1 if mode=='LIVE_PREVIEW' else 0), 'Request count mismatch')
    require(mode!='OFFLINE_PREVIEW' or len(pages)==len(cats)==1, 'Invalid offline scope')
    offers = reconcile_pages(pages)
    counts = {'unique_offers':len(offers),'observations':len(rows),
              'cross_category_offers':sum(len(o['categories'])>1 for o in offers),
              'conflicting_offers':sum(bool(o['conflict_fields']) for o in offers)}
    require(all(type(report.get(k)) is int and report[k]==v for k,v in counts.items()), 'Summary count mismatch')
    require(canonical(report['offers'])==canonical(offers), 'Reconciled offers mismatch')
    digest = hashlib.sha256(canonical(report).encode('ascii')).hexdigest()
    plan={'report_sha256':digest,'collected_at':ts.isoformat(),'policy':report['policy'],'mode':mode,
          'requested_categories':cats,'category_complete':complete,'complete':all(complete.values()),
          'full_catalog':set(cats)==set(CATEGORIES) and all(complete.values()),'page_count':len(pages),
          'http_requests':report['http_requests'],**counts,
          'unknown_availability':sum(x['availability_hint']=='UNKNOWN' for p,x in rows)}
    return plan, rows, {o['product_id']:o['conflict_fields'] for o in offers}


def validate_subset(subset, source_path):
    source, file_sha = read_report_file(source_path)
    require(file_sha == subset.get("source_file_sha256"), "Source file hash mismatch")
    included = subset["included_categories"]
    excluded = subset["excluded_categories"]
    require(isinstance(included, list) and isinstance(excluded, dict) and bool(excluded),
            "Expected included and excluded categories")
    require(all(isinstance(reason, str) and reason.strip() for reason in excluded.values()),
            "Missing reason for exclusion")

    parent, rows, _ = _validate_collection(source, excluded_from_title_check=excluded)
    categories = parent["requested_categories"]
    require(included == [c for c in categories if c not in excluded] and bool(included)
            and set(excluded) == set(categories) - set(included), "Invalid subset coverage")
    pages = [page for page in source["pages"] if page["category"] in included]
    require(canonical(subset["pages"]) == canonical(pages), "Subset pages differ from source")
    rows = [(p, item) for p, item in rows if p["category"] in included]
    offers = reconcile_pages(pages)
    complete = {c: parent["category_complete"][c] for c in included}
    counts = {
        "page_count": len(pages), "observations": len(rows), "unique_offers": len(offers),
        "cross_category_offers": sum(len(o["categories"]) > 1 for o in offers),
        "conflicting_offers": sum(bool(o["conflict_fields"]) for o in offers),
    }
    metadata = {
        **counts, "full_catalog": False, "source_report_sha256": parent["report_sha256"],
        "source_generated_at": source["generated_at"], "source_policy": parent["policy"],
        "source_http_requests": parent["http_requests"], "http_requests_to_create_subset": 0,
    }
    for key, value in metadata.items():
        require(canonical(subset.get(key)) == canonical(value), f"Subset metadata mismatch: {key}")
    identity = [subset["artifact_type"], parent["report_sha256"], included]
    plan = {
        **parent, **counts, "report_sha256": hashlib.sha256(canonical(identity).encode("ascii")).hexdigest(),
        "requested_categories": included, "category_complete": complete, "complete": all(complete.values()),
        "full_catalog": False, "http_requests": 0,
        "unknown_availability": sum(item["availability_hint"] == "UNKNOWN" for _, item in rows),
        "lineage": {
            "source_file_sha256": file_sha, "source_report_sha256": parent["report_sha256"],
            "subset_sha256": hashlib.sha256(canonical(subset).encode("ascii")).hexdigest(),
            "source_http_requests": parent["http_requests"], "excluded_categories": excluded,
        },
    }
    return plan, rows, {offer["product_id"]: offer["conflict_fields"] for offer in offers}


RUN_SQL = '''INSERT INTO bronze.inverter_scrape_runs
(report_sha256,collected_at,policy,mode,requested_categories,category_complete,complete,full_catalog,page_count,observation_count,unique_offers,http_requests)
VALUES (%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s,%s,%s,%s,%s)
ON CONFLICT (report_sha256) DO NOTHING RETURNING run_id'''
RAW_SQL = '''INSERT INTO bronze.inverter_scrape_raw
(run_id,product_id,source_url,catalog_page,page_number,html_sha256,observed_category,title,producer_text,currency,price_text,title_type_hint,availability_hint,flags,conflict_fields,raw_observation)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb)'''


def append_report(conn, report, *, allow_partial=False, source_path=None):
    plan, rows, conflicts = validate(report, source_path=source_path)
    require(plan['full_catalog'] or allow_partial, 'Partial catalog requires --allow-partial')
    require(not conn.autocommit, 'Transaction required')
    run=conn.execute(RUN_SQL,(plan['report_sha256'],plan['collected_at'],plan['policy'],plan['mode'],
        canonical(plan['requested_categories']),canonical(plan['category_complete']),plan['complete'],plan['full_catalog'],
        plan['page_count'],plan['observations'],plan['unique_offers'],plan['http_requests'])).fetchone()
    if run is None:
        run=conn.execute('SELECT run_id FROM bronze.inverter_scrape_runs WHERE report_sha256=%s',(plan['report_sha256'],)).fetchone()
        require(run is not None, 'Existing run not visible')
        if 'lineage' in plan:
            saved = conn.execute('SELECT provenance FROM bronze.inverter_subset_lineage WHERE run_id=%s', (run[0],)).fetchone()
            require(saved and saved[0] == plan['lineage'], 'Existing subset provenance differs')
        status='NO_CHANGES'
    else:
        if 'lineage' in plan:
            conn.execute('INSERT INTO bronze.inverter_subset_lineage (run_id, provenance) VALUES (%s, %s::jsonb)',
                         (run[0], canonical(plan['lineage'])))
        for p,x in rows:
            conn.execute(RAW_SQL,(run[0],x['product_id'],x['source_url'],p['url'],p['page'],p['html_sha256'],x['observed_category'],
                x['title'],x['producer_text'],x['currency'],x['price_text'],x['title_type_hint'],x['availability_hint'],
                canonical(x['flags']),canonical(conflicts[x['product_id']]),canonical(x)))
        status='INSERTED'
    count=conn.execute('SELECT count(*) FROM bronze.inverter_scrape_raw WHERE run_id=%s',(run[0],)).fetchone()
    require(count==(plan['observations'],), 'Observation count mismatch; transaction aborted')
    return {**plan,'run_id':run[0],'status':status}

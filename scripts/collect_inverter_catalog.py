"""Read-only catalog preview: saved HTML or bounded, explicitly permitted HTTP."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
from urllib.request import HTTPRedirectHandler, Request, build_opener

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.inverter_catalog import (
    BASE, CATEGORIES, MAX_BYTES, inspect_catalog_page, page_url, reconcile_pages,
)

from scraper.inverter_robots import parse_catalog_robots

AGENT = 'SolarCatalogPreview/1.0'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url: str, *, robots=False) -> bytes:
    """One direct request; no redirects, retries, cookies or resource loads."""
    with build_opener(NoRedirect()).open(Request(url, headers={'User-Agent': AGENT}), timeout=30) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError('Unexpected HTTP response')
        media = response.headers.get_content_type()
        if media not in ({'text/plain'} if robots else {'text/html', 'application/xhtml+xml'}):
            raise ValueError('Unexpected content type')
        cap = 512 * 1024 if robots else MAX_BYTES
        data = response.read(cap + 1)
        if len(data) > cap:
            raise ValueError('Response too large')
        return data


def robots_policy(data: bytes, delay: float):
    return parse_catalog_robots(data, AGENT, delay)


def parse_bytes(data: bytes, category: str, number: int) -> dict:
    if len(data) > MAX_BYTES:
        raise ValueError('HTML exceeds 20 MiB')
    page = inspect_catalog_page(data.decode('utf-8-sig'), category, number)
    page['html_sha256'] = hashlib.sha256(data).hexdigest()
    return page


def summarize(pages, categories, complete, requests, mode):
    offers = reconcile_pages(pages)
    return {'policy':'inverter-catalog-collection-v1', 'mode':mode,
            'generated_at':datetime.now(timezone.utc).isoformat(),
            'database_write':False, 'http_requests':requests,
            'requested_categories':list(categories), 'category_complete':complete,
            'complete':all(complete.values()), 'pages':pages, 'unique_offers':len(offers),
            'observations':sum(len(p['items']) for p in pages),
            'cross_category_offers':sum(len(o['categories']) > 1 for o in offers),
            'conflicting_offers':sum(bool(o['conflict_fields']) for o in offers),
            'offers':offers}


def collect(categories, *, max_pages, delay, guard, request=fetch, sleep=time.sleep, progress=lambda _: None):
    """Bounded diagnostic. Any HTTP/markup/lock failure aborts, never writes."""
    if not categories or len(set(categories)) != len(categories) or any(c not in CATEGORIES for c in categories):
        raise ValueError('Invalid categories')
    if type(max_pages) is not int or not 1 <= max_pages <= 50 or not 10 <= delay <= 300:
        raise ValueError('Invalid page limit or delay')
    pages, complete = [], {}
    requests = 0
    guard()
    progress('Checking robots.txt')
    data = request(BASE + '/robots.txt', robots=True)
    requests += 1
    guard()
    robot, effective = robots_policy(data, delay)
    for category in categories:
        seen = set()
        complete[category] = False
        for number in range(1, max_pages + 1):
            url = page_url(category, number)
            if not robot.can_fetch(AGENT, url):
                raise ValueError('robots.txt disallows category page')
            progress(f'Fetching {category} page {number} after {effective:g}s policy delay')
            sleep(effective)
            guard()
            data = request(url)
            requests += 1
            guard()
            page = parse_bytes(data, category, number)
            ids = {x['product_id'] for x in page['items']}
            if ids & seen:
                raise ValueError('Repeated product ID within category; inspect pagination')
            seen |= ids
            pages.append(page)
            progress(f'Parsed {category} page {number}: {len(page["items"])} observations')
            if page['next_url'] is None:
                complete[category] = True
                break
    return summarize(pages, categories, complete, requests, 'LIVE_PREVIEW')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--category', choices=(*CATEGORIES, 'all'), required=True)
    p.add_argument('--html', type=Path)
    p.add_argument('--live', action='store_true')
    p.add_argument('--robots-file', type=Path, help='Offline policy check only')
    p.add_argument('--confirm-source-permission', action='store_true')
    p.add_argument('--max-pages', type=int, default=2, help='Per category, 1..50')
    p.add_argument('--delay', type=float, default=10)
    a = p.parse_args(argv)
    if sum((bool(a.html), a.live, bool(a.robots_file))) != 1:
        p.error('Choose exactly one of --html, --robots-file or --live')
    if a.html and a.category == 'all':
        p.error('A saved HTML file has one category')
    try:
        if a.robots_file:
            if not 1 <= a.max_pages <= 50 or not 10 <= a.delay <= 300:
                p.error('Invalid page limit or delay')
            with a.robots_file.open('rb') as f:
                data = f.read(512 * 1024 + 1)
            robot, effective = robots_policy(data, a.delay)
            categories = CATEGORIES if a.category == 'all' else (a.category,)
            decisions = []
            for category in categories:
                for number in range(1, a.max_pages + 1):
                    url = page_url(category, number)
                    allowed, rules = robot.decision(url)
                    decisions.append({'url': url, 'allowed': allowed, 'matching_rules': rules})
            result = {'mode': 'ROBOTS_OFFLINE_CHECK', 'database_write': False,
                      'http_requests': 0, 'agent': AGENT,
                      'robots_sha256': hashlib.sha256(data).hexdigest(),
                      'effective_delay_seconds': effective,
                      'all_allowed': all(d['allowed'] for d in decisions), 'decisions': decisions}
        elif a.html:
            with a.html.open('rb') as f:
                page = parse_bytes(f.read(MAX_BYTES + 1), a.category, 1)
            result = summarize([page], [a.category], {a.category:page['next_url'] is None}, 0, 'OFFLINE_PREVIEW')
        else:
            if not a.confirm_source_permission:
                p.error('Live collection requires confirmed permission and applicable site terms')
            if not 1 <= a.max_pages <= 50 or not 10 <= a.delay <= 300:
                p.error('Invalid page limit or delay')
            from scraper.source_access import source_access
            categories = CATEGORIES if a.category == 'all' else (a.category,)
            with redirect_stdout(sys.stderr), source_access() as conn:
                # Probe the same session before each request. Loss during an
                # in-flight request remains a limitation of the cooperative lock.
                def guard():
                    if conn.execute('SELECT 1').fetchone() != (1,):
                        raise ValueError('Source lock session unavailable')
                result = collect(categories, max_pages=a.max_pages, delay=a.delay, guard=guard,
                                 progress=lambda msg: print(msg, file=sys.stderr, flush=True))
    except Exception as exc:
        p.exit(1, f'INVERTER COLLECTION FAIL: {type(exc).__name__}: {exc}\n')
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

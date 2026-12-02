"""Shared, offline Soltech catalog parsing and cross-category reconciliation."""
from __future__ import annotations
import re
from decimal import Decimal
from urllib.parse import urljoin, urlsplit, urlunsplit
from bs4 import BeautifulSoup

BASE = "https://sklepsoltech.pl"
MAX_BYTES = 20 * 1024 * 1024
PRODUCT_PATH = re.compile(r"/pl(?:_PL)?/p/[^/]+/[0-9]+/?\Z")
CATEGORIES = ("on_grid", "hybrid", "off_grid")


def product_url(href: str | None) -> str | None:
    if not href or not href.strip():
        return None
    try:
        url = urlsplit(urljoin(BASE, href.strip()))
    except ValueError:
        return None
    if (url.scheme != "https" or url.netloc.lower() != "sklepsoltech.pl"
            or not PRODUCT_PATH.fullmatch(url.path)):
        return None
    # Query/fragment are not identity. Retain the product path itself.
    return urlunsplit(("https", "sklepsoltech.pl", url.path.rstrip("/"), "", ""))


def scoped_tiles(html: str, category: str):
    if category not in CATEGORIES:
        raise ValueError("Unsupported category")
    soup = BeautifulSoup(html, "html.parser")
    modules = soup.select('[data-module-name="list_context_products"]')
    if len(modules) != 1:
        raise ValueError(f"{category}: expected one catalog module; manual review required")
    module = modules[0]
    tiles = [
        tile for tile in module.find_all("product-tile")
        if tile.find_parent(attrs={"data-module-name": True}) is module
        and not tile.find_parent("template")
    ]
    if not tiles:
        raise ValueError(f"{category}: empty catalog module; manual review required")
    return soup, tiles


def inspect_html(html: str, category: str) -> dict:
    _, tiles = scoped_tiles(html, category)
    items = []
    seen = set()
    for tile in tiles:
        title = str(tile.get("name") or "").strip()
        price = str(tile.get("price") or "").strip()
        links = sorted({url for a in tile.find_all("a", href=True)
                        if (url := product_url(a.get("href"))) is not None})
        source_url = links[0] if len(links) == 1 else None
        flags = []
        if not title:
            flags.append("MISSING_TITLE")
        if not price:
            flags.append("MISSING_PRICE")
        if not links:
            flags.append("MISSING_PRODUCT_URL")
        elif len(links) > 1:
            flags.append("AMBIGUOUS_PRODUCT_URL")
        if source_url in seen:
            flags.append("DUPLICATE_URL")
        if source_url:
            seen.add(source_url)
        # Prefix is only a provisional hint: never a technical qualification.
        prefix = title.casefold().split(maxsplit=1)[0] if title else ""
        kind = "INVERTER_TITLE_CANDIDATE" if prefix in {"inwerter", "falownik"} else "REVIEW_TITLE"
        items.append({
            "category": category, "title": title, "price_text": price,
            "source_url": source_url, "url_candidates": links,
            "availability_notifier_present": tile.find("availability-notifier-btn") is not None,
            "kind": kind, "flags": flags,
        })
    return {"policy": "inverter-catalog-preview-v1", "category": category,
            "database_write": False, "http_requests": 0,
            "tiles": len(items), "unique_product_urls": len(seen),
            "title_candidates": sum(x["kind"] == "INVERTER_TITLE_CANDIDATE" for x in items),
            "flagged_tiles": sum(bool(x["flags"]) for x in items), "items": items}



CATEGORY_PATHS = {
    "on_grid": "/inwertery-sieciowe",
    "hybrid": "/inwertery-hybrydowe",
    "off_grid": "/inwertery-wysypowe",  # Actual retailer spelling.
}


def page_url(category: str, number: int) -> str:
    if category not in CATEGORY_PATHS or type(number) is not int or not 1 <= number <= 51:
        raise ValueError("Invalid category/page number")
    return BASE + CATEGORY_PATHS[category] + (f"/{number}" if number > 1 else "")


def _next_page(soup, category: str, number: int) -> str | None:
    expected = page_url(category, number + 1)
    hints = [x.get("href") for x in soup.select('link[rel~=next]')]
    for a in soup.find_all('a'):
        if a.get('aria-label') == 'Następne produkty' or a.get_text(' ', strip=True) == 'Następne produkty':
            hints.append(a.get('href'))
    if not hints:
        # Do not silently stop when the last-page control points forward.
        for a in soup.find_all('a'):
            if a.get_text(' ', strip=True) == 'Przejdź do ostatniej strony z produktami':
                href = a.get('href') or ''
                if urljoin(BASE, href) != page_url(category, number):
                    raise ValueError('Last page control disagrees with missing next link')
        return None
    if any(not isinstance(h, str) or not h.strip() or urljoin(BASE, h) != expected for h in hints):
        raise ValueError('Conflicting or unexpected next-page URL')
    return expected


def inspect_catalog_page(html: str, category: str, number: int = 1) -> dict:
    """Strict page contract; retain uncertain metadata rather than invent it."""
    expected = page_url(category, number)
    soup, tiles = scoped_tiles(html, category)
    canon = soup.select('link[rel~=canonical]')
    if len(canon) != 1 or urljoin(BASE, canon[0].get('href') or '') != expected:
        raise ValueError('Missing or unexpected canonical category URL')
    items = []
    seen = set()
    for tile in tiles:
        title = str(tile.get('name') or '').strip()
        product_id = str(tile.get('product-id') or '').strip()
        producer = str(tile.get('producer') or '').strip() or None
        currency = str(tile.get('currency') or '').strip() or None
        price = str(tile.get('price') or '').strip()
        links = sorted({url for a in tile.find_all('a', href=True)
                        if (url := product_url(a.get('href'))) is not None})
        if (not re.fullmatch(r'[1-9][0-9]{0,11}', product_id)
                or len(links) != 1 or links[0].rsplit('/', 1)[-1] != product_id
                or product_id in seen):
            raise ValueError('Missing, duplicate or inconsistent product identity')
        seen.add(product_id)
        if not title:
            raise ValueError('Missing product title')
        flags = []
        if not producer:
            flags.append('MISSING_PRODUCER')
        if currency != 'PLN':
            flags.append('UNKNOWN_OR_NON_PLN_CURRENCY')
        if not re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,2})?', price) or Decimal(price) <= 0:
            flags.append('INVALID_PRICE')
        title_type = None
        match = re.match(r'^(?:inwerter|falownik)\s+(sieciowy|hybrydowy|wyspowy)\b', title.casefold())
        if match:
            title_type = {'sieciowy':'on_grid','hybrydowy':'hybrid','wyspowy':'off_grid'}[match[1]]
        else:
            flags.append('REVIEW_TITLE')
        buttons = tile.find_all('buy-button')
        buyable = [b.get('is-buyable') for b in buttons]
        notifier = tile.find('availability-notifier-btn') is not None
        availability = 'UNKNOWN'
        if notifier and not buttons:
            availability = 'NOTIFIER_PRESENT'
        elif not notifier and buyable == ['1']:
            availability = 'BUYABLE_HINT'
        elif not notifier and buyable == ['0']:
            availability = 'NOT_BUYABLE_HINT'
        if availability == 'UNKNOWN':
            flags.append('REVIEW_AVAILABILITY')
        if 'sol-hidden-product' in tile.get('class', []):
            flags.append('HIDDEN_TILE')
        items.append({'product_id':product_id, 'source_url':links[0], 'title':title,
                      'producer_text':producer, 'currency':currency, 'price_text':price,
                      'title_type_hint':title_type, 'observed_category':category,
                      'availability_hint':availability, 'flags':flags})
    if not items:
        raise ValueError('Empty catalog page')
    return {'category':category,'page':number,'url':expected,'next_url':_next_page(soup,category,number), 'items':items}


def reconcile_pages(pages: list[dict]) -> list[dict]:
    """One offer per source product ID. Keep all observed categories and flag disagreement."""
    offers = {}
    fields = ('source_url','title','producer_text','currency','price_text','title_type_hint','availability_hint')
    for page in pages:
        for item in page['items']:
            key = item['product_id']
            observation = {**item, 'catalog_page':page['url']}
            if key not in offers:
                offers[key] = {'product_id':key,'observations':[], 'categories':[], 'conflict_fields':[]}
            offer = offers[key]
            if item['observed_category'] not in offer['categories']:
                offer['categories'].append(item['observed_category'])
            offer['observations'].append(observation)
            offer['conflict_fields'] = [f for f in fields if len({o[f] for o in offer['observations']}) > 1]
    return list(offers.values())

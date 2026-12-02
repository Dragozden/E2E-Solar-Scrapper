from pathlib import Path
import json

import pytest
from scripts.preview_inverter_catalog import inspect_html, product_url, main


def tile(name="Inwerter testowy 6 kW", price="1234.56", href="/pl/p/Test/123", extra=""):
    return f'<product-tile name="{name}" price="{price}"><a href="{href}">produkt</a>{extra}</product-tile>'


def page(*tiles):
    return '<html><body><aside>' + tile(href="/pl/p/Unrelated/999") + '</aside><section data-module-name="list_context_products"><h2>Lista produktów</h2>' + ''.join(tiles) + '</section></body></html>'


def test_scope():
    r = inspect_html(page(tile()), "on_grid")
    assert r["tiles"] == r["unique_product_urls"] == r["title_candidates"] == 1
    assert r["items"][0]["source_url"].endswith('/123')
    assert r["items"][0]["price_text"] == "1234.56"
    assert r["database_write"] is False and r["http_requests"] == 0


def test_accessory_retained():
    r = inspect_html(page(tile(name="Optymalizator PV")), "hybrid")
    assert r["title_candidates"] == 0 and r["tiles"] == 1
    assert r["items"][0]["kind"] == "REVIEW_TITLE"


def test_notifier():
    r = inspect_html(page(tile(extra='<availability-notifier-btn/>')), "off_grid")
    assert r["items"][0]["availability_notifier_present"] is True


def test_missing_fields():
    r = inspect_html(page(tile(name="", price="", href="")), "on_grid")
    assert set(r["items"][0]["flags"]) == {"MISSING_TITLE", "MISSING_PRICE", "MISSING_PRODUCT_URL"}


def test_duplicate_retained():
    r = inspect_html(page(tile(), tile(price="999")), "hybrid")
    assert r["tiles"] == 2 and r["unique_product_urls"] == 1
    assert "DUPLICATE_URL" in r["items"][1]["flags"]


def test_ambiguous_links():
    r = inspect_html(page(tile(extra='<a href="/pl/p/Other/456">other</a>')), "on_grid")
    assert r["items"][0]["source_url"] is None
    assert "AMBIGUOUS_PRODUCT_URL" in r["items"][0]["flags"]


def test_identical_links():
    r = inspect_html(page(tile(extra='<a href="/pl/p/Test/123?x=1">same</a>')), "on_grid")
    assert not r["items"][0]["flags"]


@pytest.mark.parametrize("href", [None, "", "https://other.example/pl/p/Test/123", "http://sklepsoltech.pl/pl/p/Test/123", "https://sklepsoltech.pl@other.example/pl/p/Test/123", "/pl/c/Inwertery/14", "javascript:alert(1)", "https://sklepsoltech.pl:443/pl/p/Test/123"])
def test_reject_url(href):
    assert product_url(href) is None


@pytest.mark.parametrize("href", ["/pl/p/Test/123", "https://sklepsoltech.pl/pl/p/Test/123?x=1#anchor", "/pl/p/Test/123/"])
def test_canonical_url(href):
    assert product_url(href) == "https://sklepsoltech.pl/pl/p/Test/123"


def test_no_section():
    with pytest.raises(ValueError):
        inspect_html(tile(), "on_grid")


def test_two_sections():
    with pytest.raises(ValueError):
        inspect_html('<section data-module-name="list_context_products">Lista produktów' + tile() + '</section><section data-module-name="list_context_products">Lista produktów' + tile() + '</section>', "on_grid")


def test_cli(tmp_path, capsys):
    p = tmp_path / "sample.html"
    p.write_text(page(tile()), encoding="utf-8-sig")
    assert main(["--html", str(p), "--category", "hybrid"]) == 0
    assert json.loads(capsys.readouterr().out)["tiles"] == 1


@pytest.mark.parametrize("inner", [
    "",
    '<aside data-module-name="recommendations">' + tile() + '</aside>',
    '<template>' + tile() + '</template>',
])
def test_empty_catalog_ignores_recommendations(inner):
    html = '<main><section data-module-name="list_context_products">' + inner + '</section>' + tile() + '</main>'
    with pytest.raises(ValueError, match="manual review"):
        inspect_html(html, "off_grid")

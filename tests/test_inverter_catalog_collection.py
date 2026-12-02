import json
import pytest
from scraper.inverter_catalog import inspect_catalog_page, page_url, reconcile_pages
from scripts.collect_inverter_catalog import collect, main, robots_policy


def html(category='on_grid', number=1, ids=('123',), next_page=False, title='Falownik hybrydowy Test', price='1500.50', extra='', buy='1'):
    canon = page_url(category, number)
    nxt = page_url(category, number+1) if next_page else None
    tiles = ''.join(f'<product-tile product-id="{i}" name="{title}" producer="Test" currency="PLN" price="{price}"><a href="/pl/p/Test/{i}">Test</a><buy-button is-buyable="{buy}"></buy-button>{extra}</product-tile>' for i in ids)
    return f'<html><head><link rel="canonical" href="{canon}">{f"<link rel=next href={nxt}>" if nxt else ""}</head><body><aside><product-tile name="ignore"/></aside><section data-module-name="list_context_products"><h2>Lista produktów</h2>{tiles}</section></body></html>'


def test_scope_type_and_identity():
    p = inspect_catalog_page(html(next_page=True), 'on_grid')
    assert p['next_url'] == page_url('on_grid', 2)
    x, = p['items']
    assert x['observed_category'] == 'on_grid' and x['title_type_hint'] == 'hybrid'
    assert x['product_id'] == '123' and x['producer_text'] == 'Test' and x['currency'] == 'PLN'
    assert x['availability_hint'] == 'BUYABLE_HINT' and not x['flags']


@pytest.mark.parametrize('bad', [lambda h:h.replace('product-id="123"','product-id="456"'), lambda h:h.replace('product-id="123"',''), lambda h:h.replace('/pl/p/Test/123','/pl/p/Test/456'),lambda h:h.replace('rel="canonical"','rel="other"'), lambda h:h.replace('name="Falownik hybrydowy Test"','name=""')])
def test_fail_closed(bad):
    with pytest.raises(ValueError):
        inspect_catalog_page(bad(html()), 'on_grid')


def test_duplicates():
    with pytest.raises(ValueError):
        inspect_catalog_page(html(ids=('123','123')), 'on_grid')


@pytest.mark.parametrize('price',['','0','NaN','-1','1,50','1.123','10000000000'])
def test_bad_price(price):
    assert 'INVALID_PRICE' in inspect_catalog_page(html(price=price),'on_grid')['items'][0]['flags']


def test_accessory():
    x = inspect_catalog_page(html(title='Optymalizator PV'),'on_grid')['items'][0]
    assert x['title_type_hint'] is None and 'REVIEW_TITLE' in x['flags']


@pytest.mark.parametrize('buy,expected',[('1','BUYABLE_HINT'),('0','NOT_BUYABLE_HINT'),('true','UNKNOWN')])
def test_buyable(buy,expected):
    assert inspect_catalog_page(html(buy=buy),'on_grid')['items'][0]['availability_hint'] == expected


def test_notifier_conflict():
    assert inspect_catalog_page(html(extra='<availability-notifier-btn/>'),'on_grid')['items'][0]['availability_hint']=='UNKNOWN'


def test_next_conflicts():
    h=html(next_page=True).replace('</section>','<a href="https://example.com" aria-label="Następne produkty">next</a></section>')
    with pytest.raises(ValueError): inspect_catalog_page(h,'on_grid')


def test_duplicate_next_agrees():
    h=html(next_page=True).replace('</section>','<a href="/inwertery-sieciowe/2" aria-label="Następne produkty">next</a></section>')
    assert inspect_catalog_page(h,'on_grid')['next_url']==page_url('on_grid',2)


def test_last_page_control():
    h=html().replace('</section>','<a href="/inwertery-sieciowe/7">Przejdź do ostatniej strony z produktami</a></section>')
    with pytest.raises(ValueError): inspect_catalog_page(h,'on_grid')


def test_reconcile():
    a=inspect_catalog_page(html(),'on_grid'); b=inspect_catalog_page(html('hybrid',price='1800'),'hybrid')
    x,=reconcile_pages([a,b]); assert x['categories']==['on_grid','hybrid'] and x['conflict_fields']==['price_text'] and len(x['observations'])==2


def fake_fetch(mapping, calls):
    def get(url, **kw):
        calls.append(url)
        return mapping[url]
    return get


def test_live_partial_and_guard():
    calls=[]; guards=[]; sleeps=[]
    r=collect(['on_grid'], max_pages=1, delay=10, guard=lambda:guards.append(1), sleep=sleeps.append, request=fake_fetch({'https://sklepsoltech.pl/robots.txt':b'User-agent: *\nDisallow: /private\nCrawl-delay: 15',page_url('on_grid',1):html(next_page=True).encode()},calls))
    assert not r['complete'] and r['http_requests']==2 and r['unique_offers']==1 and sleeps==[15] and len(guards)==4


def test_live_complete():
    calls=[]
    r=collect(['on_grid'],max_pages=2,delay=10,guard=lambda:None,sleep=lambda _:None,request=fake_fetch({'https://sklepsoltech.pl/robots.txt':b'User-agent: *\nDisallow:',page_url('on_grid',1):html(next_page=True).encode(),page_url('on_grid',2):html(number=2,ids=('124',)).encode()},calls))
    assert r['complete'] and r['http_requests']==3 and r['unique_offers']==2


def test_repeated_id_across_pages():
    with pytest.raises(ValueError,match='Repeated'):
        collect(['on_grid'],max_pages=2,delay=10,guard=lambda:None,sleep=lambda _:None,request=fake_fetch({'https://sklepsoltech.pl/robots.txt':b'User-agent: *\nDisallow:',page_url('on_grid',1):html(next_page=True).encode(),page_url('on_grid',2):html(number=2).encode()},[]))


def test_robots_disallow():
    calls=[]
    with pytest.raises(ValueError,match='disallows'):
        collect(['on_grid'],max_pages=1,delay=10,guard=lambda:None,sleep=lambda _:None,request=fake_fetch({'https://sklepsoltech.pl/robots.txt':b'User-agent: *\nDisallow: /'},calls))
    assert len(calls)==1


def test_bad_robots():
    with pytest.raises(ValueError): robots_policy(b'<html>blocked</html>',10)


def test_offline_cli(tmp_path,capsys):
    p=tmp_path/'a.html'; p.write_text(html(next_page=True),encoding='utf-8-sig')
    assert main(['--html',str(p),'--category','on_grid'])==0
    r=json.loads(capsys.readouterr().out); assert not r['complete'] and r['http_requests']==0 and len(r['pages'][0]['html_sha256'])==64


def test_live_requires_permission():
    with pytest.raises(SystemExit) as exc: main(['--live','--category','on_grid'])
    assert exc.value.code==2


def test_wildcard_robots_pattern():
    robot, _ = robots_policy(b'User-agent: *\nDisallow: /inwertery*',10)
    assert not robot.can_fetch('SolarCatalogPreview/1.0', page_url('on_grid',1))


def test_guard_failure_prevents_request():
    calls=[]
    def guard():
        raise RuntimeError('lost lock')
    with pytest.raises(RuntimeError,match='lost lock'):
        collect(['on_grid'],max_pages=1,delay=10,guard=guard,sleep=lambda _:None,request=fake_fetch({},calls))
    assert calls==[]


def test_guard_failure_after_request():
    checks=[]; calls=[]
    def guard():
        checks.append(1)
        if len(checks)==4:
            raise RuntimeError('lost lock')
    with pytest.raises(RuntimeError,match='lost lock'):
        collect(['on_grid'],max_pages=1,delay=10,guard=guard,sleep=lambda _:None,request=fake_fetch({'https://sklepsoltech.pl/robots.txt':b'User-agent: *\nDisallow:',page_url('on_grid',1):html().encode()},calls))
    assert len(calls)==2

import copy
import json
import pytest
from scraper.inverter_catalog import CATEGORIES, page_url, reconcile_pages
from scraper.inverter_catalog_bronze import validate, read_report, append_report
from scripts.collect_inverter_catalog import summarize, parse_bytes, collect
from scripts.import_inverter_catalog import main


def report(cats=('on_grid',), partial=True):
    pages=[]
    for c in cats:
        url=page_url(c,1)
        nxt=page_url(c,2) if partial else None
        html=f'<link rel="canonical" href="{url}">{f"<link rel=next href={nxt}>" if nxt else ""}<section data-module-name="list_context_products"><h2>Lista produktów</h2><product-tile product-id="123" name="Falownik hybrydowy Test" producer="Test" price="1200.00" currency="PLN"><a href="/pl/p/Test/123">Test</a></product-tile></section>'
        pages.append(parse_bytes(html.encode(),c,1))
    return summarize(pages,cats,{c:not partial for c in cats},len(pages)+1,'LIVE_PREVIEW')


def test_partial():
    p,rows,_=validate(report())
    assert p['observations']==p['unknown_availability']==1 and not p['full_catalog'] and not p['complete']
    assert rows[0][1]['availability_hint']=='UNKNOWN'


def test_single_category_complete_not_full():
    p,*_=validate(report(partial=False))
    assert p['complete'] and not p['full_catalog']


def test_full_cross_category():
    p,rows,c=validate(report(CATEGORIES,False))
    assert p['full_catalog'] and p['unique_offers']==1 and len(rows)==3 and p['cross_category_offers']==1 and c=={'123':[]}


@pytest.mark.parametrize('mutate',[
    lambda r:r.update(policy='bad'),lambda r:r.update(database_write=True),lambda r:r.update(mode='ROBOTS_OFFLINE_CHECK'),
    lambda r:r.update(generated_at='2026-12-01T10:00:00'),lambda r:r.update(complete=True),
    lambda r:r.update(category_complete={'on_grid':True}),lambda r:r.update(http_requests=1),
    lambda r:r.update(unique_offers=99),lambda r:r.update(observations=0),lambda r:r.update(offers=[]),
    lambda r:r.update(requested_categories=['hybrid']),lambda r:r['pages'][0].update(page=2),
    lambda r:r['pages'][0].update(html_sha256='bad'),lambda r:r['pages'][0].update(next_url='https://evil.example/2'),
    lambda r:r['pages'][0]['items'][0].update(source_url='https://evil.example/pl/p/Test/123'),
    lambda r:r['pages'][0]['items'][0].update(product_id='124'),lambda r:r['pages'][0]['items'][0].update(availability_hint='IN_STOCK'),
    lambda r:r['pages'][0]['items'][0].update(flags=[]),lambda r:r['pages'][0]['items'][0].update(observed_category='hybrid'),
    lambda r:r['pages'][0]['items'].append(copy.deepcopy(r['pages'][0]['items'][0])),
])
def test_reject_inconsistent_reports(mutate):
    r=report(); mutate(r)
    with pytest.raises(ValueError): validate(r)


def test_digest_stable(tmp_path):
    r=report(); p=tmp_path/'report.json'; p.write_text(json.dumps(r,sort_keys=True),encoding='utf-8-sig')
    assert validate(read_report(p))[0]['report_sha256']==validate(r)[0]['report_sha256']


def test_duplicate_json_key(tmp_path):
    p=tmp_path/'bad.json'; p.write_text('{"a":1,"a":2}')
    with pytest.raises(ValueError,match='Duplicate'): read_report(p)


class FakeConnection:
    autocommit=False
    def __init__(self,existing=False, count=1): self.calls=[]; self.existing=existing; self.count=count
    def execute(self,sql,args):
        self.calls.append((sql,args))
        if 'INSERT INTO bronze.inverter_scrape_runs' in sql: self.row=None if self.existing else (7,)
        elif 'SELECT run_id' in sql: self.row=(7,)
        elif 'SELECT count' in sql: self.row=(self.count,)
        return self
    def fetchone(self): return self.row


def test_explicit_partial_gate():
    c=FakeConnection()
    with pytest.raises(ValueError,match='Partial'): append_report(c,report())
    assert not c.calls


def test_transaction_guard():
    c=FakeConnection(); c.autocommit=True
    with pytest.raises(ValueError,match='Transaction'): append_report(c,report(),allow_partial=True)
    assert not c.calls


def test_insert():
    c=FakeConnection(); p=append_report(c,report(),allow_partial=True)
    assert p['status']=='INSERTED' and p['run_id']==7 and len(c.calls)==3
    assert c.calls[1][1][12]=='UNKNOWN'


def test_idempotent():
    c=FakeConnection(existing=True); p=append_report(c,report(),allow_partial=True)
    assert p['status']=='NO_CHANGES' and not any('INSERT INTO bronze.inverter_scrape_raw' in sql for sql,_ in c.calls)


def test_count_mismatch():
    with pytest.raises(ValueError,match='Observation count'): append_report(FakeConnection(count=0),report(),allow_partial=True)


def test_cli_preview(tmp_path,capsys):
    p=tmp_path/'r.json'; p.write_text(json.dumps(report()))
    assert main(['--report',str(p)])==0
    assert json.loads(capsys.readouterr().out)['status']=='PREVIEW_ONLY'


def test_cli_requires_permission(tmp_path):
    with pytest.raises(SystemExit) as exc: main(['--report',str(tmp_path/'none'),'--apply'])
    assert exc.value.code==2


def test_progress():
    msgs=[]; url=page_url('on_grid',1)
    data=f'<link rel=canonical href="{url}"><section data-module-name="list_context_products"><h2>Lista produktów</h2><product-tile product-id="123" name="Falownik sieciowy Test" price="10" currency="PLN"><a href="/pl/p/Test/123">Test</a></product-tile></section>'.encode()
    r=collect(['on_grid'],max_pages=1,delay=10,guard=lambda:None,sleep=lambda _:None,request=lambda u,**kw:b'User-agent: *\nAllow: /' if kw.get('robots') else data,progress=msgs.append)
    assert r['complete'] and len(msgs)==3 and 'Parsed on_grid page 1' in msgs[-1]


def test_non_inverter_category_blocks_entire_import():
    data = report(CATEGORIES, False)
    data["pages"][-1]["items"][0]["title"] = "Panel PV"
    data["offers"] = reconcile_pages(data["pages"])
    data["conflicting_offers"] = 1
    conn = FakeConnection()
    with pytest.raises(ValueError, match="off_grid: no inverter titles"):
        append_report(conn, data, allow_partial=True)
    assert not conn.calls


def subset_fixture(tmp_path):
    import hashlib
    from scraper.inverter_catalog_bronze import canonical

    parent = report(CATEGORIES, False)
    parent["pages"][-1]["items"][0]["title"] = "Panel PV"
    parent["offers"] = reconcile_pages(parent["pages"])
    parent["conflicting_offers"] = 1
    raw = json.dumps(parent).encode()
    path = tmp_path / "source.json"
    path.write_bytes(raw)
    subset = {
        "artifact_type": "inverter_catalog_review_subset", "full_catalog": False,
        "included_categories": ["on_grid", "hybrid"], "excluded_categories": {"off_grid": "outside listing"},
        "pages": copy.deepcopy(parent["pages"][:2]), "page_count": 2, "observations": 2,
        "unique_offers": 1, "conflicting_offers": 0, "cross_category_offers": 1,
        "source_file_sha256": hashlib.sha256(raw).hexdigest(),
        "source_report_sha256": hashlib.sha256(canonical(parent).encode()).hexdigest(),
        "source_generated_at": parent["generated_at"], "source_policy": parent["policy"],
        "source_http_requests": 4, "http_requests_to_create_subset": 0,
    }
    return subset, path


def test_subset_round_trip(tmp_path):
    subset, path = subset_fixture(tmp_path)
    plan, rows, _ = validate(subset, source_path=path)
    assert plan["complete"] and not plan["full_catalog"] and len(rows) == 2
    assert plan["http_requests"] == 0 and plan["lineage"]["source_http_requests"] == 4
    conn = FakeConnection(count=2)
    with pytest.raises(ValueError, match="Partial"):
        append_report(conn, subset, source_path=path)
    assert not conn.calls
    inserted = append_report(conn, subset, source_path=path, allow_partial=True)
    assert inserted["status"] == "INSERTED" and "inverter_subset_lineage" in conn.calls[1][0]


@pytest.mark.parametrize("mutate", [
    lambda s: s["pages"].pop(), lambda s: s["pages"][0]["items"][0].update(price_text="99"),
    lambda s: s.update(included_categories=["on_grid"]), lambda s: s.update(unique_offers=True),
    lambda s: s.update(source_report_sha256="a"*64), lambda s: s.update(source_file_sha256="a"*64),
    lambda s: s.update(full_catalog=True), lambda s: s.update(source_http_requests=0),
])
def test_subset_rejects_tampering(tmp_path, mutate):
    subset, path = subset_fixture(tmp_path)
    mutate(subset)
    with pytest.raises(ValueError):
        validate(subset, source_path=path)


def test_subset_requires_original(tmp_path):
    subset, _ = subset_fixture(tmp_path)
    with pytest.raises(ValueError, match="source-report"):
        validate(subset)

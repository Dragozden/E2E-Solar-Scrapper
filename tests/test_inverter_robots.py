import json
import pytest
from scraper.inverter_catalog import page_url
from scripts.collect_inverter_catalog import AGENT, collect, main, robots_policy

URL = page_url('on_grid',1)
NEXT = page_url('on_grid',2)

@pytest.mark.parametrize('rules, expected', [
    ('Disallow: /*?*', (True,True)),
    ('Disallow: /*.pdf$', (True,True)),
    ('Disallow: /inwertery*', (False,False)),
    ('Disallow: /inwertery-sieciowe$', (False,True)),
    ('Disallow: /inwertery-sieciowe/*$', (True,False)),
    ('Disallow: /*sieciowe*2$', (True,False)),
    ('Disallow: /inwertery*\nAllow: /inwertery-sieciowe$', (True,False)),
    ('Allow: /inwertery\nDisallow: /inwertery-sieciowe', (False,False)),
    ('Disallow: /inwertery\nAllow: /inwertery', (True,True)),
    ('Disallow: /%69nwertery', (False,False)),
    ('Disallow: /Inwertery', (True,True)),
    ('Disallow: /inwertery-sieciowe/22$', (True,True)),
    ('Disallow: *', (False,False)),
    ('Disallow: /inwertery*/*2$', (True,False)),
    ('Disallow: /inwertery**sieciowe', (False,False)),
    ('Disallow: /inwertery\nAllow: /********************', (False,False)),
])
def test_path_rules(rules, expected):
    robot, delay = robots_policy(('User-agent: *\n'+rules).encode(), 10)
    assert tuple(robot.can_fetch(AGENT,u) for u in (URL,NEXT)) == expected
    assert delay == 10


def test_matching_groups_and_delays():
    data = b'User-agent: *\nDisallow: /\nUser-agent: OtherBot\nUser-agent: SolarCatalogPreview\nAllow: /\nCrawl-delay: 15.5\nSitemap: https://sklepsoltech.pl/sitemap.xml\nUser-agent: solarcatalogpreview\nDisallow: /inwertery-sieciowe/2$\nRequest-rate: 1/20'
    robot, delay = robots_policy(data, 10)
    assert robot.can_fetch(AGENT, URL) and not robot.can_fetch(AGENT,NEXT)
    assert delay == 20


@pytest.mark.parametrize('bad', [b'User-agent: *\nDisallow: /foo%zz', b'User-agent: *\nDisallow: /foo$bar', b'User-agent: *\nCrawl-delay: 301', b'User-agent: *\nRequest-rate: 0/1', b'User-agent: *\nCrawl-delay: unknown', b'User-agent: Solar\nDisallow: /', b'User-agent: *\nDisallow /', b'User-agent: *\nDisallow: /a b'])
def test_invalid_policy(bad):
    with pytest.raises(ValueError):
        robots_policy(bad,10)


def test_non_catalog_url_rejected():
    robot,_ = robots_policy(b'User-agent: *\nAllow: /',10)
    with pytest.raises(ValueError):
        robot.can_fetch(AGENT,'https://sklepsoltech.pl/pl/p/example/123')


def test_offline_policy(tmp_path,capsys):
    p=tmp_path/'robots.txt';p.write_bytes(b'User-agent: *\nDisallow: /inwertery-sieciowe/2$')
    assert main(['--robots-file',str(p),'--category','on_grid','--max-pages','2'])==0
    result=json.loads(capsys.readouterr().out)
    assert not result['all_allowed'] and result['http_requests']==0 and not result['database_write']
    assert [d['allowed'] for d in result['decisions']]==[True,False]


def test_wildcard_denial_prevents_http():
    calls=[]
    def request(url,**kwargs):
        calls.append(url)
        return b'User-agent: *\nDisallow: /inwertery*'
    with pytest.raises(ValueError,match='disallows'):
        collect(['on_grid'], max_pages=2,delay=10,guard=lambda:None,request=request,sleep=lambda _:None)
    assert calls==['https://sklepsoltech.pl/robots.txt']


@pytest.mark.parametrize('rate, expected', [
    ('1/1s', 10), ('1/1', 10), ('2/40s', 20), ('1/30s', 30),
    ('3/60s', 20), ('1/300s', 300),
])
def test_request_rate_seconds(rate, expected):
    robot, delay = robots_policy(f'User-agent: *\nRequest-rate: {rate}\nAllow: /'.encode(), 10)
    assert robot.can_fetch(AGENT, URL)
    assert delay == expected


@pytest.mark.parametrize('rate', ['0/1s', '1/0s', '1/301s', '1/1m', '1/1h', '1/1ss', '1/1s 09:00-17:00', '1/1.5s'])
def test_invalid_request_rate_seconds(rate):
    with pytest.raises(ValueError):
        robots_policy(f'User-agent: *\nRequest-rate: {rate}'.encode(), 10)


def test_soltech_policy_observed_groups(tmp_path, capsys):
    # Relevant rules transcribed from operator's 2026-12-01 console output.
    data = b'''User-agent: *
Content-Signal: search=yes,ai-train=no,use=reference
Allow: /
User-agent: GPTBot
Disallow: /
User-agent: AwarioSmartBot
User-agent: AwarioRssBot
Disallow: /
User-agent: *
Crawl-delay: 1
Request-rate: 1/1s
User-agent: *
Disallow: /application
Disallow: /environment
Disallow: /libraries
Allow: /environment/cache/images/
Disallow: /*/fav/add
Disallow: /*/p/comment/add
Disallow: /*/p/mail/recommend
Disallow: /*/p/q
Disallow: /*/reg
Disallow: /*/login
Disallow: /*/basket
Disallow: /*/searchquery
Disallow: /*default
Disallow: /*full
Disallow: /*?currency=
Disallow: /*?trk_e=
Disallow: /*?sort=
Disallow: /*?view=
Sitemap: https://sklepsoltech.pl/console/integration/execute/name/GoogleSitemap
'''
    p = tmp_path / 'robots.txt'
    p.write_bytes(data)
    assert main(['--robots-file', str(p), '--category', 'all', '--max-pages', '2']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['all_allowed'] and len(report['decisions']) == 6
    assert report['effective_delay_seconds'] == 10
    assert report['http_requests'] == 0 and not report['database_write']
    # Specific agent prohibitions still apply; wildcard is not an override.
    from scraper.inverter_robots import parse_catalog_robots
    bot, _ = parse_catalog_robots(data, 'GPTBot', 10)
    assert not bot.can_fetch('GPTBot', URL)


def test_rate_does_not_override_denial_or_stricter_delay():
    robot, delay = robots_policy(b'User-agent: *\nRequest-rate: 1/1s\nCrawl-delay: 25\nUser-agent: *\nDisallow: /inwertery-sieciowe/2$', 10)
    assert delay == 25
    assert robot.can_fetch(AGENT, URL) and not robot.can_fetch(AGENT, NEXT)


def test_product_scope_requires_explicit_opt_in():
    from scraper.inverter_robots import parse_catalog_robots
    robot, _ = parse_catalog_robots(b"User-agent: *\nDisallow: /pl/p/Private/\n", "SolarCatalogPreview/1.0", 10)
    public = "https://sklepsoltech.pl/pl/p/Public/123"
    with pytest.raises(ValueError):
        robot.decision(public)
    assert robot.decision(public, detail=True)[0]
    assert not robot.decision("https://sklepsoltech.pl/pl/p/Private/123", detail=True)[0]


@pytest.mark.parametrize("url", [
    "https://other.example/pl/p/Test/123",
    "https://sklepsoltech.pl/pl/p/Test/123?currency=EUR",
    "http://sklepsoltech.pl/pl/p/Test/123",
    "https://sklepsoltech.pl/login",
])
def test_product_scope_rejects_noncanonical_urls(url):
    from scraper.inverter_robots import parse_catalog_robots
    robot, _ = parse_catalog_robots(b"User-agent: *\nAllow: /\n", "SolarCatalogPreview/1.0", 10)
    with pytest.raises(ValueError):
        robot.decision(url, detail=True)

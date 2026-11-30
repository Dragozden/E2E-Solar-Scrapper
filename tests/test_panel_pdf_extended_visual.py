import copy
from decimal import Decimal
from types import SimpleNamespace
import pytest
from scraper.panel_pdf_extended import FIELDS, inspect_lines
from scraper.panel_pdf_extended_visual import POLICY, corroborate_existing_units, read_review
from scripts.approve_panel_pdf_extended_html import prepare


def fixture():
    a = SimpleNamespace(source_url='https://sklepsoltech.pl/pl/p/Panel-X/4255',
        pdf_url='https://sklepsoltech.pl/pl/p/file/abc/Trina.pdf', model='TSM-460NED9R.28',
        power=460, sha256='a'*64, page=2)
    text = 'Temperature Coefficient of VOC - 0.24% /ぎ\nTemperature Coefficient of PMAX - 0.29% /ぎ\nTemperature Coefficient of ISC 0.04% /ぎ\nMaximum System Voltage 1500V DC (IEC)\nMax Series Fuse Rating 25A'
    r = dict(pdf_sha256=a.sha256, pages_examined=[2], pages_without_text=[], fields=inspect_lines([(2,text)]))
    row = dict(source_url=a.source_url,model=a.model,catalog_power_w=460,technical_source='HTML',
        pdf_approval_id=None,is_stc_comparable=True,spec_id=40,datasheet_urls=[a.pdf_url],isc_a=Decimal('10.81'),
        temperature_quality_status='PASS',electrical_limits_quality_status='INCOMPLETE',
        **dict(zip(FIELDS,[Decimal('-0.24'),Decimal('-0.29'),Decimal('0.04'),Decimal(1500),None])))
    review=dict(policy=POLICY,source_url=a.source_url,pdf_url=a.pdf_url,model=a.model,power_w=460,pdf_sha256=a.sha256,page=2,
        fields={f:dict(raw_line=r['fields'][f]['evidence'][0]['raw_line'],value=str(row[f]),unit='%/°C') for f in FIELDS[:3]})
    return row,r,a,review


def test_verified_units_only_fill_fuse():
    row,r,a,v=fixture(); old=copy.deepcopy(r)
    repaired=corroborate_existing_units(row,r,a,v)
    assert prepare(row,repaired,a)=={FIELDS[4]:Decimal(25)}
    assert r==old and repaired['existing_unit_review']==v
    assert repaired['fields'][FIELDS[0]]['evidence'][0]['original_status']=='REVIEW_REQUIRED'


def test_default_still_refuses():
    row,r,a,v=fixture()
    with pytest.raises(ValueError): prepare(row,r,a)


@pytest.mark.parametrize('key,bad',[('pdf_sha256','b'*64),('model','different'),('page',1),('power_w',465),('pdf_url','wrong'),('source_url','wrong'),('policy','wrong')])
def test_binding(key,bad):
    row,r,a,v=fixture();v[key]=bad
    with pytest.raises(ValueError):corroborate_existing_units(row,r,a,v)


@pytest.mark.parametrize('case',['missing','changed','wrong-sign','wrong-unit','extra-row','different-text','unknown-glyph','negative-isc','non-temp','no-evidence','multiple-values'])
def test_refuses(case):
    row,r,a,v=fixture(); f=FIELDS[2]; c=r['fields'][f]; proof=v['fields'][f]
    if case=='missing':row[f]=None
    elif case=='changed':row[f]=Decimal('.05')
    elif case=='wrong-sign':proof['value']='-0.04'
    elif case=='wrong-unit':proof['unit']='%/V'
    elif case=='extra-row':c['evidence'].append(copy.deepcopy(c['evidence'][0]))
    elif case=='different-text':proof['raw_line']='unrelated'
    elif case in ('unknown-glyph','negative-isc','multiple-values'):
        raw=proof['raw_line']
        raw=raw.replace('ぎ','?') if case=='unknown-glyph' else raw.replace('0.04','-0.04') if case=='negative-isc' else raw+' / 0.05'
        c['evidence'][0]['raw_line']=proof['raw_line']=raw
    elif case=='non-temp':v['fields'][FIELDS[4]]=proof
    elif case=='no-evidence':c.update(status='NO_EVIDENCE',evidence=[])
    with pytest.raises(ValueError):corroborate_existing_units(row,r,a,v)


def test_duplicate_json_keys(tmp_path):
    p=tmp_path/'review.json';p.write_text('{"page":2,"page":1}')
    with pytest.raises(ValueError):read_review(p)


def test_bad_unreviewed_field_still_blocks():
    row,r,a,v=fixture();del v['fields'][FIELDS[0]]
    with pytest.raises(ValueError):prepare(row,corroborate_existing_units(row,r,a,v),a)

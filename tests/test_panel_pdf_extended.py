from decimal import Decimal
import json
import pytest
from scraper.panel_pdf_extended import FIELDS, inspect_lines, inspect_pdf, normalize, parse_tail
from scripts.preview_panel_pdf_extended import gap_plan, read_job, trusted_pdf

@pytest.mark.parametrize('field,raw,expected', [
 (FIELDS[0], '−0,25 %/°C', '-0.25'),
 (FIELDS[1], '%/K -0.29', '-0.29'),
 (FIELDS[2], '( %/°C) 0.046', None), # unsupported internal parenthesis spacing, safe refusal
 (FIELDS[2], '0.046%/℃', '0.046'),
 (FIELDS[3], 'DC 1,500 V (IEC)', '1500'),
 (FIELDS[3], '1500VDC', '1500'),
 (FIELDS[3], '1000 V or 1500 V', None),
 (FIELDS[3], '1500 V*', None),
 (FIELDS[4], '35A', '35'),
 (FIELDS[4], '25 A / 30 A', None),
 (FIELDS[0], '-0.25%/', None),
 (FIELDS[0], '0.25%/°C', None),
 (FIELDS[1], '0%/°C', None),
 (FIELDS[2], '0.3%/°C', None),
])
def test_tails(field, raw, expected):
    value = parse_tail(field, normalize(raw))
    assert value == (Decimal(expected) if expected is not None else None)


def test_risen_style_page():
    rows = inspect_lines([(2, 'PACKAGING CONFIGURATION Temperature Coefficient of Voc -0.25%/°C\nTemperature Coefficient of Isc 0.046%/°C\nTemperature Coefficient of Pmax -0.29%/°C\nMaximum System Voltage 1500VDC\nPackaging box dimensions 2395×1110×1260 Max Series Fuse Rating 35A\nLimiting Reverse Current 35A')])
    assert [rows[f]['value'] for f in FIELDS] == ['-0.25','-0.29','0.046','1500','35']
    assert all(r['status']=='CANDIDATE_ONLY' and r['evidence'][0]['page']==2 for r in rows.values())


def test_conflicting_pages():
    r=inspect_lines([(1,'Maximum Series Fuse Rating 25 A'),(2,'Maximum Series Fuse Rating 30 A')])[FIELDS[4]]
    assert r['status']=='REVIEW_REQUIRED' and r['value'] is None and len(r['evidence'])==2


def test_identical_duplicate():
    r=inspect_lines([(1,'Maximum Series Fuse Rating 25 A'),(2,'Maximum Series Fuse Rating 25.0 A')])[FIELDS[4]]
    assert r['status']=='CANDIDATE_ONLY'


def test_bad_row_blocks_good():
    r=inspect_lines([(1,'Maximum System Voltage 1500 V'),(2,'Maximum System Voltage 1000 V or 1500 V')])[FIELDS[3]]
    assert r['status']=='REVIEW_REQUIRED'


def test_fuse_below_isc():
    assert inspect_lines([(1,'Maximum Series Fuse Rating 15 A')],isc_a=16)[FIELDS[4]]['status']=='REVIEW_REQUIRED'


def test_reverse_current_not_fuse():
    assert inspect_lines([(1,'Limiting Reverse Current 35A')])[FIELDS[4]]['status']=='NO_EVIDENCE'


def test_polish():
    r=inspect_lines([(1,'Maksymalny prąd nominalny bezpiecznika 30A\nWspółczynnik temperaturowy V OC −0,25 %/°C')])
    assert r[FIELDS[4]]['value']=='30' and r[FIELDS[0]]['value']=='-0.25'


def test_invalid_pdf(tmp_path):
    p=tmp_path/'bad.pdf'; p.write_bytes(b'not PDF')
    with pytest.raises(ValueError): inspect_pdf(p)

URL='https://sklepsoltech.pl/pl/p/Test/123'
PDF='https://sklepsoltech.pl/pl/p/file/hash/file.pdf'

def row():
    return dict(overall_rank=1,source_url=URL,title='Panel',model='A-500',catalog_power_w=500,isc_a=16,datasheet_urls=[PDF],pdf_source_url=None,**dict.fromkeys(FIELDS))

def test_plan_no_files():
    r=gap_plan([row()]); assert r['items'][0]['state']=='LINKED_PDF_NOT_LOCAL' and not r['database_write']


def test_plan_exact_local_match(tmp_path):
    d=tmp_path/'folder'; d.mkdir(); (d/'document.pdf').write_bytes(b'test'); (d/'job.json').write_text(json.dumps(dict(source_url=URL,pdf_url=PDF,power_w=500,model='A-500')))
    assert gap_plan([row()],tmp_path)['items'][0]['state']=='LOCAL_PDF_REVIEW'
    changed=row(); changed['catalog_power_w']=505
    assert gap_plan([changed],tmp_path)['items'][0]['state']=='LINKED_PDF_NOT_LOCAL'


def test_no_link_and_missing_model():
    r=row();r['model']=None;r['datasheet_urls']=[]
    out=gap_plan([r])['items'][0]
    assert out['state']=='NO_LINKED_PDF' and 'model' in out['missing_fields']


def test_trusted_pdf():
    assert trusted_pdf(PDF) and not trusted_pdf('https://evil.test/file.pdf') and not trusted_pdf(PDF+'?x=1')

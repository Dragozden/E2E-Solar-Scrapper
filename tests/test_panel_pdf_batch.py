from pathlib import Path
import pytest
from scraper.panel_pdf_batch import (FIELDS, batch, crop_box, inspect_document, layout_text, reconcile, safe_pdf)
from scraper.panel_pdf_extended import inspect_lines

URL='https://sklepsoltech.pl/pl/p/Panel/123'
PDF='https://sklepsoltech.pl/pl/p/file/hash/file.pdf'
F=FIELDS[4]

def methods(text):
    return inspect_lines([(2,text)])

@pytest.mark.parametrize('other,expected', [('Maximum Series Fuse Rating 25.0 A','DIAGNOSTIC_CANDIDATE'),('Maximum Series Fuse Rating 30 A','CONFLICT'),('Maximum Series Fuse Rating 25 A / 30 A','REVIEW_REQUIRED'),('','DIAGNOSTIC_CANDIDATE')])
def test_reconcile(other,expected):
    r=reconcile({'standard':methods('Maximum Series Fuse Rating 25 A'),'layout':methods(other)})
    assert r[F]['status']==expected
    assert (r[F]['value'] is not None)==(expected=='DIAGNOSTIC_CANDIDATE')

def test_no_evidence():
    assert reconcile({'standard':methods('')})[F]['status']=='NO_EVIDENCE'

def test_negative_isc_stays_blocked():
    r=reconcile({'standard':methods('Temperature Coefficient of ISC -0.045%/°C'),'layout':methods('Temperature Coefficient of ISC 0.045%/°C')})
    assert r[FIELDS[2]]['status']=='REVIEW_REQUIRED'

def test_layout_exact_aliases():
    t=layout_text('Maksymalne napięcie układu\n1500 V DC (IEC)\nMaksymalny prąd nominalny bezpiecznika dla\npołączenia szeregowego 25A')
    r=methods(t);assert r[F]['value']=='25' and r[FIELDS[3]]['value']=='1500'

def test_no_generic_protection_alias():
    assert methods(layout_text('Maksymalny prąd wsteczny 25 A'))[F]['status']=='NO_EVIDENCE'

class Page:
    bbox=(10,20,110,220)

def test_bbox():
    assert crop_box(Page(),[0,.25,.5,.75])==(10,70,60,170)

@pytest.mark.parametrize('box', [[],[0,0,1,2],[0,0,0,1],[False,0,1,1],[0,0,float('nan'),1]])
def test_invalid_bbox(box):
    with pytest.raises(ValueError):crop_box(Page(),box)

@pytest.mark.parametrize('name',['../x.pdf','..\\x.pdf','C:x.pdf','x.txt','/x.pdf',''])
def test_unsafe_path(tmp_path,name):
    with pytest.raises(ValueError):safe_pdf(tmp_path,name)

def plan():
    return dict(policy='pdf-extended-preview-v1',database_write=False,items=[dict(source_url=URL,model='A500',power_w=500,linked_pdf_urls=[PDF],missing_fields=[F])])

def manifest(**kwargs):
    return dict(version=1,jobs=[dict(dict(source_url=URL,pdf_url=PDF,file='a.pdf'),**kwargs)])

def fake(path,**kwargs):
    return dict(fields=reconcile({'standard':methods('Max Series Fuse Rating 25A')}))

def test_missing_local(tmp_path):
    r=batch(plan(),manifest(),tmp_path);assert r['counts']=={'MISSING_LOCAL_FILE':1}

def test_unlinked(tmp_path):
    assert batch(plan(),manifest(pdf_url=PDF+'?x=1'),tmp_path)['counts']=={'UNLINKED_DOCUMENT':1}

def test_stale_gap(tmp_path):
    assert batch(plan(),manifest(source_url=URL+'4'),tmp_path)['counts']=={'NOT_IN_CURRENT_GAPS':1}

def test_batch_candidate(tmp_path):
    (tmp_path/'a.pdf').touch();r=batch(plan(),manifest(),tmp_path,inspector=fake)
    assert r['counts']=={'ALL_MISSING_VALUES_FOUND_REVIEW':1} and not r['database_write'] and not r['model_verified']

def test_duplicate_job(tmp_path):
    m=manifest();m['jobs']*=2
    with pytest.raises(ValueError):batch(plan(),m,tmp_path)

def test_error_isolated(tmp_path):
    (tmp_path/'a.pdf').write_bytes(b'bad');r=batch(plan(),manifest(),tmp_path)
    assert r['counts']=={'ERROR':1}

def test_invalid_pdf_before_import(tmp_path):
    p=tmp_path/'bad.pdf';p.write_bytes(b'bad')
    with pytest.raises(ValueError):inspect_document(p)

def test_hash_before_import(tmp_path):
    p=tmp_path/'bad.pdf';p.write_bytes(b'%PDF-test')
    with pytest.raises(ValueError,match='hash mismatch'):inspect_document(p,expected_hash='0'*64)

from decimal import Decimal
from types import SimpleNamespace
import copy
import pytest
from scripts.approve_panel_pdf_extended_html import prepare, FIELDS

D='a'*64
URL='https://sklepsoltech.pl/pl/p/Panel-X/4211'
PDF='https://sklepsoltech.pl/pl/p/file/abc/Panel-X.pdf'


def fixture():
    args=SimpleNamespace(source_url=URL,pdf_url=PDF,model='X-470',power=470,sha256=D,page=2)
    row=dict(source_url=URL,model=args.model,catalog_power_w=470,technical_source='HTML',
             pdf_approval_id=None,is_stc_comparable=True,spec_id=22,datasheet_urls=[PDF],isc_a=Decimal('14.66'),
             temperature_quality_status='INCOMPLETE',electrical_limits_quality_status='PASS',
             **dict(zip(FIELDS,map(Decimal,['-0.25','-0.29','0.045','1500','25']))))
    row[FIELDS[2]]=None
    report=dict(pdf_sha256=D,pages_examined=[2],pages_without_text=[],fields={f:dict(status='CANDIDATE_ONLY',value=v,evidence=[{'page':2}]) for f,v in zip(FIELDS,['-0.25','-0.29','0.045','1500','25'])})
    return row,report,args


def test_single_missing():
    assert prepare(*fixture()) == {FIELDS[2]:Decimal('0.045')}


def test_no_evidence_for_existing_ok():
    r,p,a=fixture();p['fields'][FIELDS[0]]=dict(status='NO_EVIDENCE',value=None,evidence=[])
    assert prepare(r,p,a)=={FIELDS[2]:Decimal('0.045')}


def test_repeat_noop():
    r,p,a=fixture();r.update(prepare(r,p,a));assert prepare(r,p,a)=={}


@pytest.mark.parametrize('key,value',[('source_url','https://other.test/x'),('model','X-471'),('catalog_power_w',471),('technical_source','PDF_APPROVED'),('pdf_approval_id',3),('is_stc_comparable',False),('spec_id',None),('datasheet_urls',[]),('datasheet_urls','bad'),('temperature_quality_status','REVIEW'),('electrical_limits_quality_status','REVIEW'),('isc_a',26),(FIELDS[0],Decimal('-0.30'))])
def test_row_reject(key,value):
    r,p,a=fixture();r[key]=value
    with pytest.raises(ValueError):prepare(r,p,a)


@pytest.mark.parametrize('key,value',[('source_url','https://other.test/x'),('pdf_url','https://other.test/x.pdf'),('model',''),('power',999),('sha256','b'*64),('page',1)])
def test_args_reject(key,value):
    r,p,a=fixture();setattr(a,key,value)
    with pytest.raises(ValueError):prepare(r,p,a)


@pytest.mark.parametrize('key,value',[('pdf_sha256','b'*64),('pages_examined',[1,2]),('pages_without_text',[2])])
def test_report_reject(key,value):
    r,p,a=fixture();p[key]=value
    with pytest.raises(ValueError):prepare(r,p,a)


@pytest.mark.parametrize('key,value',[('status','NO_EVIDENCE'),('status','REVIEW_REQUIRED'),('evidence',[]),('evidence',[{'page':1}]),('value','0.20001'),('value','NaN'),('value','-0.01')])
def test_field_reject(key,value):
    r,p,a=fixture();p['fields'][FIELDS[2]][key]=value
    with pytest.raises(ValueError):prepare(r,p,a)

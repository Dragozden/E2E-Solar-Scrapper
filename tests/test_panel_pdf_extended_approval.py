from decimal import Decimal
import copy
import pytest
from scripts.approve_panel_pdf_extended import prepare, FIELDS

D = 'a'*64


def fixture():
    vals = ['-0.25','-0.29','0.046','1500','35']
    row = dict(model='RSM',catalog_power_w=620,approved_stc_provenance_pass=True,is_stc_comparable=True,
               spec_id=1,pdf_sha256=D,pdf_page=2,isc_a=Decimal('16'),temperature_quality_status='INCOMPLETE',
               electrical_limits_quality_status='INCOMPLETE',**dict.fromkeys(FIELDS))
    row['max_system_voltage_v']=Decimal('1500')
    report = dict(pdf_sha256=D,pages_examined=[2],pages_without_text=[],fields={f:dict(status='CANDIDATE_ONLY',value=v,evidence=[{'page':2}]) for f,v in zip(FIELDS,vals)})
    return row,report


def run(row,report):
    return prepare(row,report,model='RSM',power=620,digest=D)


def test_fills_only_missing():
    row,report=fixture()
    assert run(row,report)=={f:Decimal(report['fields'][f]['value']) for f in FIELDS if f!='max_system_voltage_v'}


def test_repeat_is_noop():
    row,report=fixture()
    row.update(run(row,report))
    assert run(row,report)=={}


@pytest.mark.parametrize('key,value',[('model','OTHER'),('catalog_power_w',621),('approved_stc_provenance_pass',False),('is_stc_comparable',False),('spec_id',None),('pdf_sha256','b'*64),('pdf_page',1),('isc_a',36),('temperature_quality_status','REVIEW'),('electrical_limits_quality_status','REVIEW'),('max_system_voltage_v',1000)])
def test_reject_row(key,value):
    row,report=fixture();row[key]=value
    with pytest.raises(ValueError):run(row,report)


@pytest.mark.parametrize('key,value',[('pdf_sha256','b'*64),('pages_examined',[1,2]),('pages_without_text',[2])])
def test_reject_report(key,value):
    row,report=fixture();report[key]=value
    with pytest.raises(ValueError):run(row,report)


@pytest.mark.parametrize('key,value',[('status','REVIEW_REQUIRED'),('evidence',[]),('value','-0.25001'),('value','NaN')])
def test_reject_field(key,value):
    row,report=fixture();report['fields'][FIELDS[0]][key]=value
    with pytest.raises(ValueError):run(row,report)


@pytest.mark.parametrize('field,value',[(FIELDS[0],'0'),(FIELDS[1],'-1.01'),(FIELDS[2],'-0.01'),(FIELDS[3],'2001'),(FIELDS[4],'61')])
def test_reject_out_of_range(field,value):
    row,report=fixture();report['fields'][field]['value']=value
    with pytest.raises(ValueError):run(row,report)

from decimal import Decimal
import pytest
from scraper.panel_raw_recovery import FIELDS, recover
from scripts.preview_panel_raw_recovery import report


def one(label, raw, field):
    return recover([dict(label=label,value=raw)], [field])[field]

@pytest.mark.parametrize('label,raw,field,value', [
    ('Maksymalny prąd bezpiecznika','35 A',FIELDS[4],'35'),
    ('Maksymalne napięcie systemowe','1500 V DC, maksymalny prąd bezpiecznika: 30 A.',FIELDS[4],'30'),
    ('Maksymalne napięcie systemowe','1500 V DC, maksymalny prąd bezpiecznika: 30 A.',FIELDS[3],'1500'),
    ('Maks. napięcie systemu','DC 1500 V (IEC)',FIELDS[3],'1500'),
    ('Maks. napięcie systemowe','1500 V DC',FIELDS[3],'1500'),
    ('Wsp. temperaturowy V OC','−0,25 %/°C',FIELDS[0],'-0.25'),
    ('Wsp. temperaturowy P max','−0,29 %/°C',FIELDS[1],'-0.29'),
    ('Wsp. temperaturowy I SC','+0,046 %/°C',FIELDS[2],'0.046'),
])
def test_direct(label,raw,field,value):
    result=one(label,raw,field)
    assert result['status']=='DIRECT_CANDIDATE'
    assert result['value']==Decimal(value)

@pytest.mark.parametrize('label,raw,field', [
    ('Maks. zabezpieczenie szeregowe','25 A',FIELDS[4]),
    ('Maksymalne zabezpieczenie nadprądowe','35 A',FIELDS[4]),
    ('Maks. prąd zwrotny','30 A',FIELDS[4]),
    ('Maks. napięcie systemowe','1000 V lub 1500 V DC*',FIELDS[3]),
    ('Maks. napięcie systemowe','1000–1500 V',FIELDS[3]),
    ('Maksymalny prąd bezpiecznika','do 35 A',FIELDS[4]),
    ('Maksymalny prąd bezpiecznika','25 A / 30 A',FIELDS[4]),
    ('Wsp. temperaturowy V OC','0,25 %/°C',FIELDS[0]),
    ('Wsp. temperaturowy I SC','−0,046 %/°C',FIELDS[2]),
    ('Model wg karty katalogowej','AIKO-A495-MCE54Mw','model'),
])
def test_review(label,raw,field):
    assert one(label,raw,field)['status']=='REVIEW_REQUIRED'


def test_conflicting_and_below_isc():
    rows=[dict(label='Maksymalny prąd bezpiecznika',value=x) for x in ('25 A','30 A')]
    assert recover(rows,[FIELDS[4]])[FIELDS[4]]['status']=='REVIEW_REQUIRED'
    assert recover(rows[:1],[FIELDS[4]],isc_a=26)[FIELDS[4]]['status']=='REVIEW_REQUIRED'


def test_does_not_use_operating_temperature_or_change_present_fields():
    rows=[dict(label='Zakres temperatury pracy',value='−40…+85 °C'),dict(label='Maksymalny prąd bezpiecznika',value='30 A')]
    assert recover(rows,[FIELDS[0]])=={FIELDS[0]:dict(status='NO_EVIDENCE',value=None,evidence=[])}
    assert recover(rows,[])=={}


def test_report_counts_and_provenance():
    rows=[(3,'url',5,'hash','parser',14,'PASS','INCOMPLETE',-.24,-.28,.046,1500,None,'MODEL',
           [dict(label='Maksymalny prąd bezpiecznika',value='30 A')])]
    r=report(rows)
    assert r['database_write'] is False and r['http_requests']==0
    assert r['field_counts']=={'DIRECT_CANDIDATE':1}
    assert r['offers_all_missing_direct']==1
    assert r['items'][0]['spec_hash']=='hash'


def test_malformed_rows_fail_closed():
    with pytest.raises(ValueError):
        recover({'label':'foo'},FIELDS)

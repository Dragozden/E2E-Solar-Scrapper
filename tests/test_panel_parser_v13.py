"""Offline parser regression for replayed retailer evidence (no network)."""
import pytest
from scraper.panel_detail_specs import _normalize, parse_panel_details, PARSER_VERSION

URL = 'https://sklepsoltech.pl/pl/p/test/1234'

def norm(*pairs):
    return _normalize([dict(label=k, value=v) for k,v in pairs])

@pytest.mark.parametrize('label,value,field,expected', [
    ('Maksymalny prąd bezpiecznika','35 A','max_series_fuse_a',35),
    ('Maks. napięcie systemu','DC 1500 V (IEC)','max_system_voltage_v',1500),
    ('Wsp. temperaturowy V OC','−0,25 %/°C','temp_coeff_voc_pct_c',-.25),
    ('Wsp. temperaturowy P max','−0,29 %/°C','temp_coeff_pmax_pct_c',-.29),
    ('Wsp. temperaturowy I SC','+0,046 %/°C','temp_coeff_isc_pct_c',.046),
])
def test_exact_evidence(label,value,field,expected):
    values, issues = norm((label,value))
    assert values[field] == expected and issues == []

def test_combined_value():
    values, issues = norm(('Maksymalne napięcie systemowe','1500 V DC, maksymalny prąd bezpiecznika: 30 A.'))
    assert values == {'max_system_voltage_v':1500,'max_series_fuse_a':30} and not issues

@pytest.mark.parametrize('label,value,field', [
    ('Maks. napięcie systemowe','1000 V lub 1500 V DC*','max_system_voltage_v'),
    ('Maks. napięcie systemowe','1000 V / 1500 V','max_system_voltage_v'),
    ('Maks. zabezpieczenie szeregowe','25 A','max_series_fuse_a'),
    ('Maksymalne zabezpieczenie nadprądowe','35 A','max_series_fuse_a'),
    ('Maks. prąd zwrotny','30 A','max_series_fuse_a'),
    ('Maks. bezpiecznik szeregowy','25 A lub 30 A','max_series_fuse_a'),
    ('Wsp. temperaturowy V OC','0,25 %/°C','temp_coeff_voc_pct_c'),
    ('Wsp. temperaturowy V OC','−0,25 do −0,20 %/°C','temp_coeff_voc_pct_c'),
])
def test_ambiguous_not_published(label,value,field):
    values, issues = norm((label,value))
    assert field not in values and 'ambiguous_'+field in issues

def test_conflicting_explicit_values():
    values, issues = norm(('Maks. bezpiecznik szeregowy','25 A'),('Maksymalny prąd bezpiecznika','30 A'))
    assert 'max_series_fuse_a' not in values and 'ambiguous_max_series_fuse_a' in issues

def test_fuse_below_isc():
    values, issues = norm(('Isc','16 A'),('Maks. bezpiecznik szeregowy','15 A'))
    assert 'max_series_fuse_a' not in values and 'ambiguous_max_series_fuse_a' in issues

def test_grouped_unicode_and_conflict():
    values, issues = norm(('Współczynniki temperaturowe','Pmax −0,28%/°C, Voc −0,24%/°C, Isc +0,046%/°C'),('Wsp. temperaturowy V OC','−0,25 %/°C'))
    assert values['temp_coeff_pmax_pct_c']==-.28 and values['temp_coeff_isc_pct_c']==.046
    assert 'conflicting_temp_coeff_voc_pct_c' in issues

def test_model_variant_remains_unresolved():
    values,_ = norm(('Model wg karty katalogowej','AIKO-A495-MCE54Mw'))
    assert 'model' not in values

def test_raw_preserved_and_version():
    sample = parse_panel_details('<div class="product-description"><table><tr><td>Wsp. temperaturowy V OC</td><td>−0,25 %/°C</td></tr></table></div>',URL)
    assert sample.attributes_raw[0]['value']=='−0,25 %/°C'
    assert sample.parser_version == PARSER_VERSION == 'panel-details-v1.3'
    assert sample.values['temp_coeff_voc_pct_c']==-.25

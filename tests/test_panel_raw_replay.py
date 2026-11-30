from copy import deepcopy
from decimal import Decimal
from datetime import datetime, timezone
from types import ModuleType
import sys

import pytest
from scraper.panel_raw_recovery import FIELDS
from scripts import replay_panel_raw_recovery as replay


def row():
    return dict(source_url='https://sklepsoltech.pl/pl/p/example/1', spec_id=42,
                spec_hash='a'*64, parser_version='panel-details-v1.2',
                fetched_at=datetime(2026,11,24,tzinfo=timezone.utc), page_title='example',
                attributes_raw=[dict(label='Maksymalny prąd bezpiecznika',value='30 A')],
                normalized_values={'voc_v':45,'rated_power_w':500,'other':'unchanged'},
                datasheet_urls=['https://example.invalid/a.pdf'], parse_issues=['combined_warranty_needs_review'],
                pdf_approval_id=5, isc_a=Decimal('14.48'), temperature_status='PASS', limits_status='INCOMPLETE',
                temperature_issues=[], limits_issues=[], unknown_issues=[],
                temp_coeff_voc_pct_c=Decimal('-.25'),temp_coeff_pmax_pct_c=Decimal('-.29'),
                temp_coeff_isc_pct_c=Decimal('.045'), max_system_voltage_v=Decimal('1500'),
                max_series_fuse_a=None,model='TEST-500')


def test_missing_only_and_provenance():
    original=row(); copy=deepcopy(original)
    p,v=replay.prepare(original)
    assert original==copy
    assert v['max_series_fuse_a']==30
    assert all(v[k]==x for k,x in original['normalized_values'].items())
    assert p['expected_screening'] is True
    assert v['_raw_recovery']['parent_spec_id']==42
    assert v['_raw_recovery']['fields']['max_series_fuse_a']['evidence'][0]['raw_value']=='30 A'
    assert p['original_fetched_at']==str(original['fetched_at'])
    assert p['pdf_approval_id']==5
    assert p['new_spec_hash']==replay.prepare(original)[0]['new_spec_hash']


def test_partial_recovery():
    r=row();r['temp_coeff_voc_pct_c']=None;r['temperature_status']='INCOMPLETE'
    p,v=replay.prepare(r)
    assert p['expected_screening'] is False
    assert set(p['fields'])=={FIELDS[4]}


@pytest.mark.parametrize('change',[
    {'unknown_issues':['unknown']}, {'limits_issues':['conflicting_max_series_fuse_a']},
    {'limits_status':'REVIEW'}, {'temperature_status':'REVIEW'},
    {'max_series_fuse_a':Decimal('25')},
    {'normalized_values':{'max_series_fuse_a':'malformed'}},
    {'attributes_raw':[dict(label='Maks. zabezpieczenie szeregowe',value='30 A')]},
    {'attributes_raw':[dict(label='Maksymalny prąd bezpiecznika',value='10 A')]},
    {'attributes_raw':[dict(label='Maksymalny prąd bezpiecznika',value='25 A'),dict(label='Maksymalny prąd bezpiecznika',value='30 A')]},
    {'attributes_raw':[dict(label='Model wg karty katalogowej',value='TEST-500')], 'model':None},
])
def test_refuse_unsafe_or_present(change):
    r=row();r.update(change)
    assert replay.prepare(r) is None


def test_hash_bound_to_parent_and_evidence():
    r=row(); p,_=replay.prepare(r)
    r['spec_id']=43
    assert replay.prepare(r)[0]['new_spec_hash']!=p['new_spec_hash']
    r['spec_id']=42;r['attributes_raw'][0]['value']='35 A'
    assert replay.prepare(r)[0]['new_spec_hash']!=p['new_spec_hash']


class Cursor:
    def __init__(self, r, *, busy=False, invalid=False):
        self.r=r;self.busy=busy;self.invalid=invalid;self.calls=[];self.result=None
    def execute(self, sql, params=None):
        self.calls.append((sql,params))
        if 'pg_try_advisory_xact_lock' in sql: self.result=(not self.busy,)
        elif sql==replay.SQL:self.result=[tuple(self.r[c] for c in replay.COLS)]
        elif sql==replay.INSERT:self.result=(99,)
        elif sql==replay.VERIFY:
            self.result=(99,5,not self.invalid,True,'PASS','PASS',Decimal('-.25'),Decimal('-.29'),Decimal('.045'),Decimal('1500'),Decimal('30'),'TEST-500')
    def fetchone(self):return self.result
    def fetchall(self):return self.result


@pytest.fixture
def dependencies(monkeypatch):
    for module in ('psycopg','psycopg.types','psycopg.types.json','scraper.source_access'):
        monkeypatch.setitem(sys.modules,module,ModuleType(module))
    sys.modules['psycopg.types.json'].Jsonb=lambda v:v
    sys.modules['scraper.source_access'].LOCK_KEY=(1397705807,1)


def test_apply_checks_and_preserves_snapshot(dependencies):
    r=row(); c=Cursor(r); plan,_=replay.build_plan([r]); result=replay.execute_replay(c,plan)
    assert result[0]['new_spec_id']==99
    params=next(p for s,p in c.calls if s==replay.INSERT)
    assert params[1]==r['fetched_at'] and params[3]==r['attributes_raw']
    assert params[5]==r['datasheet_urls'] and params[6]==r['parse_issues']
    assert params[4]['max_series_fuse_a']==30
    assert sum(s==replay.INSERT for s,_ in c.calls)==1


@pytest.mark.parametrize('reason',['busy','changed','invalid'])
def test_fail_closed(dependencies,reason):
    r=row();plan,_=replay.build_plan([r]);c=Cursor(r,busy=reason=='busy',invalid=reason=='invalid')
    if reason=='changed': r['spec_id']=43
    with pytest.raises(RuntimeError): replay.execute_replay(c,plan)
    assert sum(s==replay.INSERT for s,_ in c.calls)==int(reason=='invalid')

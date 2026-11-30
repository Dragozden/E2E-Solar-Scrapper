"""Conservative voltage grammar regression from the LONGi 620 batch report."""
from decimal import Decimal
import pytest
from scraper.panel_pdf_extended import FIELDS, inspect_lines, normalize, parse_tail

V = FIELDS[3]
@pytest.mark.parametrize('tail,expected', [
    ('DC1500V (IEC/UL)', '1500'),
    ('DC1500V (IEC/UL) Hailstone Test 25mm Hailstone at the speed of 23m/s', '1500'),
    ('1500 V DC (IEC / UL) Hailstone Test 35 mm Hailstone at the speed of 27.5 m/s', '1500'),
    ('1500 V (IEC)', '1500'),
    ('1000 V (IEC/UL) or 1500 V', None),
    ('DC1500V (IEC/UL) Hailstone Test 25mm Hailstone at the speed of 23m/s 1000 V', None),
    ('DC1500V (IEC/UL) Hailstone Test 25mm', None),
    ('DC1500V (IEC/UL) other model', None),
    ('DC1500V (IEC/UL) Hailstone Test 25mm Hailstone at the speed of 23m/s*', None),
    ('DC1500V Hailstone Test 25mm Hailstone at the speed of 23m/s', None),
    ('DC2500V (IEC/UL)', None),
    ('DC1500V (IEC/UL) / 1000V', None),
])
def test_voltage_tail(tail, expected):
    assert parse_tail(V, normalize(tail)) == (Decimal(expected) if expected is not None else None)


def test_longi_report_rows_and_raw_evidence():
    raw = 'Maximum System Voltage DC1500V (IEC/UL) Hailstone Test 25mm Hailstone at the speed of 23m/s'
    rows = inspect_lines([(2, 'UL type 29 Temperature Coefficient of Voc -0.230%/℃\nIEC Class C Temperature Coefficient of Pmax -0.280%/℃\nBifaciality 80±5% Temperature Coefficient of Isc +0.045%/℃\n'+raw+'\nMaximum Series Fuse Rating 35A')])
    assert all(r['status']=='CANDIDATE_ONLY' for r in rows.values())
    assert Decimal(rows[V]['value']) == Decimal(1500)
    assert rows[V]['evidence'][0]['raw_line'] == raw
    assert Decimal(rows[FIELDS[2]]['value']) == Decimal('0.045')


def test_conflicting_second_row_stays_review():
    rows = inspect_lines([(2,'Maximum System Voltage DC1500V (IEC/UL)\nMaximum System Voltage 1000V')])
    assert rows[V]['status'] == 'REVIEW_REQUIRED'

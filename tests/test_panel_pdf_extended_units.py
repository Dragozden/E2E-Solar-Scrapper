"""Regression: field-specific symbols and degree-like glyph in JA Solar PDF."""
from decimal import Decimal
import pytest
from scraper.panel_pdf_extended import FIELDS, inspect_lines, normalize, parse_tail

@pytest.mark.parametrize('field,raw,expected', [
    (FIELDS[0], '(β_Voc) -0,250%/ºC', '-0.250'),
    (FIELDS[1], '(γ_Pmp) -0,290%/ºC', '-0.290'),
    (FIELDS[2], '(α_lsc) +0,045%/ºC', '0.045'),
    (FIELDS[2], '(α_Isc) +0.045%/°C', '0.045'),
    (FIELDS[2], '(α_lsc) -0,045%/ºC', None),
    (FIELDS[0], '(α_Isc) -0,250%/ºC', None),
    (FIELDS[1], '(γ_Pmp) -0,29%/oC', None),
    (FIELDS[0], '(β_Voc) -0.25%/ºC or -0.30%/ºC', None),
    (FIELDS[2], '(α_Isc) +0.045%/ºC*', None),
    (FIELDS[0], '(β_Voc) -0.25%/°C (other model)', None),
    (FIELDS[1], '(unknown) -0.29%/°C', None),
])
def test_temperature_notation(field,raw,expected):
    assert parse_tail(field, normalize(raw)) == (Decimal(expected) if expected is not None else None)


def test_reported_ja_rows_keep_negative_isc_in_review():
    rows = inspect_lines([(2, 'Współczynnik temperaturowy Voc (β_Voc) -0,250%/ºC\n'
        'Współczynnik temperaturowy Pmax (γ_Pmp) -0,290%/ºC\n'
        'Współczynnik temperaturowy Isc (α_lsc) -0,045%/ºC\n'
        'Znamionowa moc maks. (Pmax) [W] 337 341 344 348 352 356 Maksymalny bezpiecznik szeregowy 25 A')])
    assert rows[FIELDS[0]]['value'] == '-0.250'
    assert rows[FIELDS[1]]['value'] == '-0.290'
    assert rows[FIELDS[2]]['status'] == 'REVIEW_REQUIRED'
    assert rows[FIELDS[2]]['value'] is None
    assert '-0,045' in rows[FIELDS[2]]['evidence'][0]['raw_line']
    assert rows[FIELDS[3]]['status'] == 'NO_EVIDENCE'
    assert rows[FIELDS[4]]['value'] == '25'

import pytest
from unittest.mock import patch
from scraper.inverter_detail_specs import parse_inverter_scalars

URL = "https://sklepsoltech.pl/pl/p/Test/123"


@pytest.mark.parametrize("text,expected", [("2 / 1+1",[1,1]), ("2 / 2+1",[2,1]),
                                         ("2 / 1",None), ("2 / 0+1",None)])
def test_tracker_structure(text, expected):
    with patch("scraper.inverter_detail_specs.raw_attribute_rows", return_value=[
        {"label":"Liczba MPPT / wejścia na MPPT","value":text}
    ]):
        result = parse_inverter_scalars("",URL)
    assert result["values"].get("mppt_inputs") == expected


@pytest.mark.parametrize("text,expected", [("160–1000 V",["160","1000"]),
    ("160-1000 V",["160","1000"]), ("1000–160 V",None), ("160–1000 A",None)])
def test_voltage_range(text,expected):
    with patch("scraper.inverter_detail_specs.raw_attribute_rows", return_value=[
        {"label":"Zakres napięcia pracy PV","value":text}
    ]):
        result = parse_inverter_scalars("",URL)
    assert result["values"].get("pv_operating_range_v") == expected


def test_conditional_current_keeps_string_counts():
    with patch("scraper.inverter_detail_specs.raw_attribute_rows", return_value=[
        {"label":"Maks. prąd wejściowy PV na MPPT",
         "value":"30 A przy dwóch stringach / 20 A przy jednym stringu"}
    ]):
        result = parse_inverter_scalars("",URL)
    assert result["values"]["max_input_by_string_count_a"] == {"1":"20", "2":"30"}
    assert "max_input_per_mppt_a" not in result["values"]


def test_total_input_count_is_kept_separate():
    with patch("scraper.inverter_detail_specs.raw_attribute_rows", return_value=[
        {"label":"Liczba MPPT / maks. liczba wejść","value":"2 / 4"},
        {"label":"Zakres napięcia MPPT","value":"200–1000 V"},
        {"label":"Pełny zakres napięcia MPPT przy obciążeniu znamionowym","value":"370–800 V"}
    ]):
        result = parse_inverter_scalars("",URL)
    assert result["values"]["mppt_and_total_inputs"] == {"mppt_count":2,"total_inputs":4}
    assert "mppt_inputs" not in result["values"]
    assert result["values"]["pv_operating_range_v"] == ["200","1000"]
    assert result["values"]["full_load_mppt_range_v"] == ["370","800"]


def test_pdf_links_deduplicate_and_reject_credentials():
    html = (
        '<a href="/docs/spec.PDF#page=2">Datasheet</a>'
        '<a href="/docs/spec.PDF#page=3">Copy</a>'
        '<a href="https://manufacturer.example/manual.pdf">Manual</a>'
        '<a href="https://user:pass@manufacturer.example/private.pdf">Private</a>'
        '<a href="http://manufacturer.example/insecure.pdf">Insecure</a>'
        '<a href="javascript:alert(1)">Invalid</a>'
    )
    with patch("scraper.inverter_detail_specs.raw_attribute_rows", return_value=[]):
        result = parse_inverter_scalars(html, URL)
    assert result["document_links"] == [
        {"url":"https://sklepsoltech.pl/docs/spec.PDF","label":"Datasheet"},
        {"url":"https://manufacturer.example/manual.pdf","label":"Manual"},
    ]

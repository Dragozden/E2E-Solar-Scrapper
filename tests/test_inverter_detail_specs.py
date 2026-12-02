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

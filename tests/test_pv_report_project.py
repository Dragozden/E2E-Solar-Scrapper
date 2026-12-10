import pytest
from dashboard.pv_economics import yield_report_project_match

CONTEXT = {"panel_url": "panel", "inverter_id": "1260", "module_count": 6}


def test_match_handles_catalog_id_type():
    assert yield_report_project_match({"project_context": dict(CONTEXT, inverter_id=1260)}, CONTEXT) == "matched"


@pytest.mark.parametrize("field,value", [("panel_url", "other"), ("inverter_id", "other"),
                                        ("module_count", 7), ("module_count", True), ("module_count", "6")])
def test_different_configuration_does_not_match(field, value):
    assert yield_report_project_match({"project_context": dict(CONTEXT, **{field: value})}, CONTEXT) == "mismatch"


def test_legacy_report_is_unlinked():
    assert yield_report_project_match({}, CONTEXT) == "unlinked"


def test_malformed_binding_is_mismatch():
    assert yield_report_project_match({"project_context": []}, CONTEXT) == "mismatch"

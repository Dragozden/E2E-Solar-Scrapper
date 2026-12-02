import json
import pytest
from dashboard.pv_project import project_inputs


def saved():
    return {"schema": "e2e-solar-project-v1", "selection": {
        "panel_url": "panel", "inverter_id": "1260", "module_count": 6},
        "assumptions": {"cold_cell_c": -20, "inverter_count": 1},
        "costs": {"extra_cost_pln": 1500},
        "checks": {"forged_status": "approved"}}


def test_restores_only_assumptions_with_catalog_id_type():
    result = project_inputs(json.dumps(saved()).encode(), ["panel"], [1260])
    assert result == {"pv_panel": "panel", "pv_inverter": 1260, "pv_module_count": 6,
                      "pv_cold_c": -20.0, "pv_extra_cost": 1500.0}


@pytest.mark.parametrize("field,value", [("module_count", True), ("module_count", 0),
                                        ("module_count", 1.5), ("panel_url", "removed")])
def test_rejects_invalid_selection(field, value):
    data = saved()
    data["selection"][field] = value
    with pytest.raises(ValueError):
        project_inputs(json.dumps(data).encode(), ["panel"], [1260])


@pytest.mark.parametrize("cold", [float("nan"), float("inf"), -101, 26, True])
def test_rejects_invalid_temperature(cold):
    data = saved()
    data["assumptions"]["cold_cell_c"] = cold
    with pytest.raises(ValueError):
        project_inputs(json.dumps(data).encode(), ["panel"], [1260])


@pytest.mark.parametrize("payload", [b"[]", b"{}", b"null", b"bad", b"x" * (2*1024*1024+1)], ids=["array", "empty", "null", "invalid", "oversized"])
def test_rejects_malformed_or_oversized_file(payload):
    with pytest.raises(ValueError):
        project_inputs(payload, ["panel"], [1260])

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
                      "pv_cold_c": -20.0, "pv_extra_cost": 1500.0,
                      "pv_hot_c": 70.0, "pv_has_vmp_source": False, "pv_beta_vmp": -0.3,
                      "pv_evidence_model": "", "pv_evidence_url": ""}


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


def test_restores_scenario_evidence_and_temperature():
    data = saved()
    data["assumptions"].update(hot_cell_c=65, beta_vmp_pct_c=-0.25,
                               evidence_model="model", evidence_url="https://example.com/manual")
    result = project_inputs(json.dumps(data).encode(), ["panel"], [1260])
    assert result["pv_hot_c"] == 65
    assert result["pv_beta_vmp"] == -0.25
    assert result["pv_has_vmp_source"] is True
    assert result["pv_evidence_model"] == "model"

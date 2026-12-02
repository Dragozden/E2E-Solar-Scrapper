import pytest
from dashboard.pv_economics import project_cash_flows


def scenario(**changes):
    inputs = dict(annual_ac_kwh=1000, self_use_fraction=0.5, avoided_pln_kwh=1,
                  export_pln_kwh=0.5, investment_pln=1000, annual_cost_pln=50,
                  years=2, discount_rate=0, degradation_rate=0)
    return project_cash_flows(**{**inputs, **changes})


def test_balances():
    r = scenario()
    assert r["npv_pln"] == 400
    assert r["horizon_roi"] == 0.4
    assert r["simple_payback_years"] == pytest.approx(1000/700)
    assert r["years"][0]["net_pln"] == 700


def test_discount_and_degradation():
    r = scenario(discount_rate=0.1, degradation_rate=0.1)
    assert r["npv_pln"] == pytest.approx(-1000 + 700/1.1 + 625/1.1**2)
    assert r["years"][1]["export_kwh"] == 450


def test_loss_making_export():
    r = scenario(self_use_fraction=0, export_pln_kwh=-0.1)
    assert r["simple_payback_years"] is None
    assert r["npv_pln"] == -1300


@pytest.mark.parametrize("changes", [dict(investment_pln=0), dict(years=0),
                                    dict(annual_ac_kwh=float("nan")), dict(self_use_fraction=1.1)])
def test_invalid_inputs(changes):
    with pytest.raises(ValueError):
        scenario(**changes)

"""Constant-price annual cash flows for a user-defined PV scenario."""
from math import isfinite


def project_cash_flows(*, annual_ac_kwh, self_use_fraction, avoided_pln_kwh,
                       export_pln_kwh, investment_pln, annual_cost_pln,
                       years, discount_rate, degradation_rate):
    amounts = (annual_ac_kwh, avoided_pln_kwh, investment_pln, annual_cost_pln)
    if not all(isfinite(x) and x >= 0 for x in amounts) or investment_pln == 0:
        raise ValueError("Expected finite nonnegative amounts and a positive investment")
    if not isfinite(export_pln_kwh) or not isfinite(discount_rate) or discount_rate < 0:
        raise ValueError("Invalid export price or discount rate")
    if not 0 <= self_use_fraction <= 1 or not 0 <= degradation_rate <= 1:
        raise ValueError("Invalid fraction")
    if type(years) is not int or not 1 <= years <= 100:
        raise ValueError("Expected an integer horizon of 1 to 100 years")

    cumulative = npv = -investment_pln
    payback = None
    flows = []
    for year in range(1, years + 1):
        production = annual_ac_kwh * (1 - degradation_rate) ** (year - 1)
        self_use = production * self_use_fraction
        export = production - self_use
        savings = self_use * avoided_pln_kwh
        proceeds = export * export_pln_kwh
        net = savings + proceeds - annual_cost_pln
        if payback is None and cumulative < 0 <= cumulative + net:
            payback = year - 1 - cumulative / net
        cumulative += net
        npv += net / (1 + discount_rate) ** year
        flows.append(dict(year=year, self_use_kwh=self_use, export_kwh=export,
                          savings_pln=savings, export_revenue_pln=proceeds,
                          net_pln=net, cumulative_pln=cumulative))
    return dict(years=flows, npv_pln=npv, simple_payback_years=payback,
                horizon_roi=cumulative / investment_pln)


def annual_yield_from_report(report):
    """Read a complete simulated year and verify its monthly energy balance."""
    if not isinstance(report, dict) or not isinstance(report.get("annual"), dict):
        raise ValueError("Expected a report object with annual totals")
    monthly = report["monthly"]
    if not isinstance(monthly, list) or not all(isinstance(row, dict) for row in monthly):
        raise ValueError("Expected monthly records")
    if len(monthly) != 12:
        raise ValueError("Expected twelve months")
    months = [row["month"] for row in monthly]
    if not all(isinstance(month, str) and len(month) == 6 and month.isascii() and month.isdigit() for month in months):
        raise ValueError("Expected YYYYMM month identifiers")
    year = months[0][:4]
    if int(year) < 1:
        raise ValueError("Invalid calendar year")
    if months != [f"{year}{month:02d}" for month in range(1, 13)]:
        raise ValueError("Expected consecutive months from one year")
    from calendar import monthrange
    for month, row in enumerate(monthly, 1):
        if type(row["hours"]) is not int or row["hours"] != monthrange(int(year), month)[1] * 24:
            raise ValueError("Incomplete month")
        if type(row["ac_kwh"]) not in (int, float) or not isfinite(row["ac_kwh"]) or row["ac_kwh"] < 0:
            raise ValueError("Invalid monthly AC energy")
    annual = report["annual"]["ac_kwh"]
    if type(annual) not in (int, float) or not isfinite(annual) or annual < 0 or abs(sum(row["ac_kwh"] for row in monthly) - annual) > 0.001:
        raise ValueError("Annual energy differs from monthly total")
    return annual



def yield_report_project_match(report, context):
    """Compare equipment identifiers and module count; this does not authenticate a report."""
    binding = report.get("project_context")
    if binding is None:
        return "unlinked"
    if not isinstance(binding, dict):
        return "mismatch"
    count = binding.get("module_count")
    if type(count) is not int or count < 1:
        return "mismatch"
    return "matched" if (
        binding.get("panel_url") == context.get("panel_url")
        and str(binding.get("inverter_id")) == str(context.get("inverter_id"))
        and count == context.get("module_count")
    ) else "mismatch"

"""Read editable assumptions from a saved project; results are recalculated."""
import json
from math import isfinite

MAX_PROJECT_BYTES = 2 * 1024 * 1024


def project_inputs(payload, panel_urls, inverter_ids):
    if len(payload) > MAX_PROJECT_BYTES:
        raise ValueError("Plik projektu przekracza 2 MiB.")
    try:
        project = json.loads(payload)
        if not isinstance(project, dict) or project.get("schema") != "e2e-solar-project-v1":
            raise ValueError("Nieobsługiwany format projektu.")
        selection = project["selection"]
        assumptions = project["assumptions"]
        panel = selection["panel_url"]
        inverter = str(selection["inverter_id"])
        ids = {str(value): value for value in inverter_ids}
        if panel not in panel_urls or inverter not in ids:
            raise ValueError("Wybranych urządzeń nie ma w bieżącym katalogu.")
        count = selection["module_count"]
        cold = assumptions["cold_cell_c"]
        extra = project["costs"]["extra_cost_pln"]
        if extra is None:
            extra = 0.0
        if type(count) is not int or not 1 <= count <= 10000:
            raise ValueError("Nieprawidłowa liczba modułów.")
        if type(cold) not in (int, float) or not isfinite(cold) or not -100 <= cold <= 25:
            raise ValueError("Nieprawidłowa temperatura ogniwa.")
        if type(extra) not in (int, float) or not isfinite(extra) or extra < 0:
            raise ValueError("Nieprawidłowe koszty dodatkowe.")
        if type(assumptions["inverter_count"]) is not int or assumptions["inverter_count"] != 1:
            raise ValueError("Projektant obsługuje jeden falownik.")
        hot = assumptions.get("hot_cell_c", 70.0)
        beta = assumptions.get("beta_vmp_pct_c")
        model = assumptions.get("evidence_model")
        url = assumptions.get("evidence_url")
        if type(hot) not in (int, float) or not isfinite(hot) or not 25 <= hot <= 120:
            raise ValueError("Nieprawidłowa maksymalna temperatura ogniwa.")
        if beta is not None and (type(beta) not in (int, float) or not isfinite(beta) or not -5 <= beta <= -0.001):
            raise ValueError("Nieprawidłowy współczynnik temperaturowy Vmp.")
        if any(value is not None and not isinstance(value, str) for value in (model, url)):
            raise ValueError("Nieprawidłowe źródło Vmp.")
        return {"pv_hot_c": float(hot), "pv_has_vmp_source": beta is not None,
                "pv_beta_vmp": float(beta) if beta is not None else -0.3,
                "pv_evidence_model": model or "", "pv_evidence_url": url or "", "pv_panel": panel, "pv_inverter": ids[inverter], "pv_module_count": count,
                "pv_cold_c": float(cold), "pv_extra_cost": float(extra)}
    except (KeyError, TypeError, UnicodeError, json.JSONDecodeError, OverflowError) as exc:
        raise ValueError("Plik nie zawiera poprawnej konfiguracji projektu.") from exc

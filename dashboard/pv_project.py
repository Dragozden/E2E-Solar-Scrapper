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
        return {"pv_panel": panel, "pv_inverter": ids[inverter], "pv_module_count": count,
                "pv_cold_c": float(cold), "pv_extra_cost": float(extra)}
    except (KeyError, TypeError, UnicodeError, json.JSONDecodeError, OverflowError) as exc:
        raise ValueError("Plik nie zawiera poprawnej konfiguracji projektu.") from exc

"""Pair selection and direct-input STC current assessment."""
from decimal import Decimal, ROUND_FLOOR
from datetime import datetime, timezone
import json
import psycopg
import streamlit as st
from psycopg.rows import dict_row
from dashboard.db import connection_config
from dashboard.pv_project import project_inputs
from dashboard.pv_scenario import scenario_query

st.set_page_config(page_title="Projektant PV", layout="wide")
st.title("Projektant PV")
st.caption("Wybierz urządzenia i liczbę modułów. Sprawdź koszty, uzupełnij warunki projektu i przejdź do opłacalności.")

@st.cache_data(ttl=300)
def options():
    with psycopg.connect(**connection_config(), row_factory=dict_row) as conn:
        panels = conn.execute("select source_url, title from gold.panel_technical_comparison order by title").fetchall()
        inverters = conn.execute("select product_id, title from gold.inverter_technical_catalog order by title").fetchall()
    return panels, inverters

try:
    panels, inverters = options()
    if not panels or not inverters:
        st.info("Katalog wymaga ofert paneli i falowników.")
        st.stop()
    panel_labels = {p["source_url"]:p["title"] for p in panels}
    inverter_labels = {i["product_id"]:i["title"] for i in inverters}
    for key, default in {"pv_module_count": 20, "pv_cold_c": -15.0, "pv_extra_cost": 0.0, "pv_hot_c": 70.0, "pv_has_vmp_source": False,
                         "pv_beta_vmp": -0.3, "pv_evidence_model": "", "pv_evidence_url": ""}.items():
        st.session_state.setdefault(key, default)
    with st.expander("Wróć do zapisanego projektu"):
        uploaded = st.file_uploader("Wczytaj zapisaną konfigurację projektu", type=["json"])
        if uploaded is not None and st.button("Zastosuj konfigurację z pliku"):
            try:
                restored = project_inputs(uploaded.getvalue(), panel_labels, inverter_labels)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.session_state.update(restored)
                st.success("Wczytano założenia. Ceny i kontrole przeliczono według bieżącego katalogu.")
    st.subheader("Wybierz urządzenia")
    panel_column, inverter_column = st.columns(2)
    with panel_column:
        panel = st.selectbox("Panel", list(panel_labels), format_func=panel_labels.get, key="pv_panel")
    with inverter_column:
        inverter = st.selectbox("Falownik", list(inverter_labels), format_func=inverter_labels.get, key="pv_inverter")
    module_count = st.number_input("Liczba modułów w instalacji", min_value=1, max_value=10000, key="pv_module_count")
    with psycopg.connect(**connection_config(), row_factory=dict_row) as conn:
        row = conn.execute("select * from gold.pv_single_string_current_screen where panel_url=%s and inverter_id=%s",
                           (panel, inverter)).fetchone()
except (psycopg.Error, ValueError):
    st.error("Nie udało się odczytać danych projektanta.")
    st.stop()

if row is None:
    st.info("Ta para wymaga ponownego zbudowania danych projektanta.")
    st.stop()
summary = st.container()
cost_tab, checks_tab, save_tab = st.tabs(["Koszty instalacji", "Kontrole elektryczne", "Zapis projektu"])
with checks_tab:
    labels = {"within_stc_current_limits":"Prądy STC mieszczą się w limitach",
              "operating_current_above_limit":"Prąd roboczy przekracza limit wejścia",
              "isc_above_limit":"Prąd zwarciowy przekracza limit MPPT",
              "review":"Dane wymagają weryfikacji"}
    st.subheader(labels[row["stc_current_result"]])
    reasons = {"panel_quality":"jakość specyfikacji panelu", "imp_a":"prąd roboczy panelu",
               "isc_a":"prąd zwarciowy panelu", "single_string_max_a":"limit prądu wejścia",
               "max_isc_per_mppt_a":"limit zwarciowy MPPT", "invalid_panel_currents":"spójność prądów panelu",
               "invalid_inverter_limits":"spójność limitów falownika"}
    if row["review_reasons"]:
        st.write("Do weryfikacji: " + ", ".join(reasons.get(x,x) for x in row["review_reasons"]))
    def amps(value):
        return "Brak danych" if value is None else f"{value:.2f} A"
    a,b=st.columns(2)
    a.metric("Imp panelu", amps(row["imp_a"]))
    a.metric("Limit wejścia", amps(row["single_string_max_a"]))
    b.metric("Isc panelu", amps(row["isc_a"]))
    b.metric("Limit Isc na MPPT", amps(row["max_isc_per_mppt_a"]))
    st.caption("Dobór stringu wymaga także napięć przy temperaturach projektowych, tolerancji, warunków promieniowania i ograniczeń producenta.")

extra_cost = None
total_investment = None
voltage_check = {"status": "review"}
power_check = {"status": "review"}

with cost_tab:
    st.subheader("Koszt urządzeń")
    st.caption("Wycena obejmuje moduły i jeden falownik. Montaż, konstrukcja i pozostałe wyposażenie wymagają osobnej wyceny.")
    try:
        with psycopg.connect(**connection_config(), row_factory=dict_row) as conn:
            costs = conn.execute("""
                select p.price_pln as panel_price, p.scraped_at as panel_observed_at,
                       i.price_pln as inverter_price, i.collected_at as inverter_observed_at,
                       p.voc_v, p.temp_coeff_voc_pct_c, p.max_system_voltage_v,
                       p.is_technical_comparable, i.max_pv_voltage_v, p.technical_power_w,
                       i.max_pv_input_w, i.max_input_per_mppt_w, p.model
                from gold.panel_technical_comparison p
                cross join gold.inverter_technical_catalog i
                where p.source_url=%s and i.product_id=%s
            """, (panel, inverter)).fetchone()
    except psycopg.Error:
        st.error("Nie udało się odczytać cen urządzeń.")
        st.stop()
    if costs is None or costs["panel_price"] is None or costs["inverter_price"] is None:
        st.info("Do wyceny brakuje ceny panelu lub falownika.")
    else:
        panel_cost = module_count * costs["panel_price"]
        a,b,c = st.columns(3)
        a.metric("Moduły razem", f"{panel_cost:,.2f} zł")
        b.metric("Jeden falownik", f"{costs['inverter_price']:,.2f} zł")
        c.metric("Suma urządzeń", f"{panel_cost + costs['inverter_price']:,.2f} zł")
        st.write(f"Obserwacja ceny panelu: {costs['panel_observed_at']}.")
        st.write(f"Obserwacja ceny falownika: {costs['inverter_observed_at']}.")

        extra_cost = st.number_input("Pozostałe koszty instalacji [zł]", min_value=0.0, key="pv_extra_cost")
        st.caption("Wpisz wycenę montażu, konstrukcji, okablowania i pozostałego wyposażenia.")
        total_investment = float(panel_cost + costs["inverter_price"]) + extra_cost
        st.metric("Łączna kwota inwestycji", f"{total_investment:,.2f} zł")
        if st.button("Przenieś koszt do opłacalności"):
            st.session_state["pending_investment_pln"] = total_investment
            st.session_state["design_cost_context"] = {
                "panel": panel_labels[panel], "inverter": inverter_labels[inverter],
                "module_count": module_count, "panel_url": panel,
                "inverter_id": inverter, "extra_cost_pln": extra_cost,
                "investment_pln": total_investment,
            }
            st.switch_page("pages/1_Opłacalność_PV.py")

with checks_tab:
    st.subheader("Napięcie obwodu otwartego na mrozie")
    cold_c = st.number_input("Minimalna temperatura ogniwa [°C]", min_value=-100.0, max_value=25.0, key="pv_cold_c")
    st.caption("Temperatura −15°C jest scenariuszem testowym. W projekcie wymagana jest temperatura dobrana dla lokalizacji.")
    voltage_fields = ("voc_v", "temp_coeff_voc_pct_c", "max_system_voltage_v", "max_pv_voltage_v")
    if costs is None or any(costs[k] is None for k in voltage_fields) or not costs["is_technical_comparable"]:
        st.info("Brakuje zakwalifikowanych parametrów napięcia tej pary.")
    elif costs["voc_v"] <= 0 or costs["temp_coeff_voc_pct_c"] >= 0 or min(costs["max_system_voltage_v"], costs["max_pv_voltage_v"]) <= 0:
        st.info("Parametry napięcia wymagają weryfikacji.")
    else:
        voc = Decimal(str(costs["voc_v"]))
        beta = Decimal(str(costs["temp_coeff_voc_pct_c"]))
        cold_voc = voc * (1 + beta * (Decimal(str(cold_c)) - 25) / 100)
        ceiling = min(Decimal(str(costs["max_system_voltage_v"])), Decimal(str(costs["max_pv_voltage_v"])))
        count = int((ceiling / cold_voc).to_integral_value(rounding=ROUND_FLOOR))
        voltage_check = {
            "status": "voc_ceiling_calculated", "module_voc_v": str(cold_voc),
            "voltage_ceiling_v": str(ceiling), "max_modules_by_voc": count,
        }
        x,y = st.columns(2)
        x.metric("Voc modułu przy zadanej temperaturze", f"{cold_voc:.2f} V")
        y.metric("Górna granica modułów według Voc", str(count))
        st.write(f"Limit napięcia dla tej pary: {ceiling} V.")
        st.caption("Wynik dotyczy napięcia obwodu otwartego. Zakres roboczy MPPT i pozostałe wymagania projektu wymagają osobnej kontroli.")

    st.subheader("Moc modułów i limit wejściowy")
    if costs is None or costs["technical_power_w"] is None or not costs["is_technical_comparable"]:
        st.info("Do obliczenia mocy instalacji brakuje zakwalifikowanej mocy modułu.")
    else:
        array_w = module_count * costs["technical_power_w"]
        power_check = {
            "status": "review" if costs["max_pv_input_w"] is None else (
                "array_power_above_limit" if array_w > costs["max_pv_input_w"] else "within_array_stc_power_limit"),
            "array_stc_w": str(array_w),
            "max_pv_input_w": None if costs["max_pv_input_w"] is None else str(costs["max_pv_input_w"]),
            "max_input_per_mppt_w": None if costs["max_input_per_mppt_w"] is None else str(costs["max_input_per_mppt_w"]),
        }
        st.metric("Moc zainstalowana modułów STC", f"{array_w / 1000:.3f} kWp")
        limit = costs["max_pv_input_w"]
        if limit is None:
            st.info("Maksymalna moc wejściowa PV falownika wymaga potwierdzenia w dokumentacji.")
        elif array_w > limit:
            st.error(f"Moc modułów {array_w:,.0f} W przekracza limit wejściowy PV {limit:,.0f} W.")
        else:
            st.write(f"Moc modułów mieści się w limicie wejściowym PV {limit:,.0f} W.")
        if costs["max_input_per_mppt_w"] is not None:
            st.write(f"Limit mocy jednego MPPT: {costs['max_input_per_mppt_w']:,.0f} W.")
        st.caption("Ta kontrola dotyczy mocy znamionowej STC. Rozdział mocy na trackery i kwalifikacja elektryczna wymagają pozostałych danych projektu.")


    st.subheader("Rozdział modułów na MPPT")
    st.caption("Ocena obejmuje identyczne moduły i jeden string na każdy użyty tracker. Nie obejmuje równoległego łączenia stringów.")
    hot_c = st.number_input("Maksymalna temperatura ogniwa [°C]", min_value=25.0, max_value=120.0, key="pv_hot_c")
    st.caption("Temperatura 70°C jest scenariuszem testowym i wymaga doboru dla lokalizacji oraz montażu.")
    has_vmp_source = st.checkbox("Mam źródło współczynnika temperaturowego Vmp dla wybranego modelu", key="pv_has_vmp_source")
    beta_vmp = evidence_model = evidence_url = None
    if has_vmp_source:
        beta_vmp = st.number_input("Współczynnik temperaturowy Vmp [%/°C]", min_value=-5.0, max_value=-0.001, format="%.3f", key="pv_beta_vmp")
        evidence_model = st.text_input("Model panelu wskazany w źródle Vmp", key="pv_evidence_model")
        evidence_url = st.text_input("Adres źródła współczynnika Vmp", key="pv_evidence_url")
        st.caption(f"Model w katalogu: {costs['model'] if costs else 'brak'}. Wartość współczynnika należy przepisać ze źródła; domyślna jest wyłącznie przykładem.")
    scenario = None
    try:
        with psycopg.connect(**connection_config(), row_factory=dict_row) as conn:
            scenario = conn.execute(scenario_query(), {
                "panel_url": panel, "inverter_id": inverter, "module_count": module_count,
                "cold_cell_c": cold_c, "hot_cell_c": hot_c, "beta_vmp_pct_c": beta_vmp,
                "evidence_model": evidence_model, "evidence_url": evidence_url,
            }).fetchone()
    except (psycopg.Error, ValueError):
        st.error("Nie udało się obliczyć rozdziału modułów.")
    if scenario:
        statuses = {
            "review": "Dane do rozdziału modułów wymagają uzupełnienia lub weryfikacji.",
            "empty_voltage_window": "Brak długości stringu spełniającej zakres napięć.",
            "current_limit": "Prądy modułu przekraczają limit wejściowy.",
            "no_integer_allocation": "Nie można rozdzielić tej liczby modułów w zadanych granicach.",
            "candidate": "Obliczono wariant rozdziału modułów do dalszej weryfikacji.",
        }
        st.write(statuses.get(scenario["allocation_status"], "Wynik wymaga weryfikacji."))
        if scenario["min_modules"] is not None and scenario["max_modules"] is not None:
            st.write(f"Zakres według napięć: {scenario['min_modules']:.0f}–{scenario['max_modules']:.0f} modułów w stringu.")
        if scenario["modules_per_active_tracker"] is not None:
            st.write("Moduły na kolejnych użytych MPPT: " + " / ".join(map(str, scenario["modules_per_active_tracker"])))
            power_labels = {
                "review": "Limity mocy wymagają uzupełnienia lub weryfikacji.",
                "array_power_above_limit": "Przekroczona graniczna moc wejściowa PV.",
                "tracker_power_above_limit": "Przekroczona graniczna moc jednego MPPT.",
                "within_stc_power_limits": "Rozdział mieści się w udokumentowanych limitach mocy STC.",
            }
            st.write(power_labels.get(scenario["power_status"], "Wynik mocy wymaga weryfikacji."))
        if scenario["beta_vmp_pct_c"] is None:
            st.info("Potrzebny jest współczynnik Vmp, dokładna nazwa modelu zgodna z katalogiem i adres źródła. Współczynnik Pmax ani Voc nie zastępuje współczynnika Vmp.")
    st.caption("Wynik wykorzystuje dane katalogowe i źródło podane przez użytkownika. Nie potwierdza pełnej kwalifikacji elektrycznej instalacji.")

with save_tab:
    st.subheader("Zapis konfiguracji")
    st.caption("Plik zachowuje wybrane urządzenia, założenia, obserwacje cen i wyniki częściowych kontroli. Pełny dobór stringów pozostaje do weryfikacji.")

    def json_value(value):
        if isinstance(value, Decimal):
            return str(value)
        if hasattr(value, "isoformat"):
            return value.isoformat()
        raise TypeError(f"Unsupported project value: {type(value).__name__}")

    project = {
        "schema": "e2e-solar-project-v1",
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "selection": {
            "panel_url": panel, "panel_title": panel_labels[panel],
            "inverter_id": inverter, "inverter_title": inverter_labels[inverter],
            "module_count": module_count,
        },
        "assumptions": {"cold_cell_c": cold_c, "inverter_count": 1, "hot_cell_c": hot_c,
                        "beta_vmp_pct_c": beta_vmp, "evidence_model": evidence_model, "evidence_url": evidence_url},
        "catalog_snapshot": costs,
        "costs": {"extra_cost_pln": extra_cost, "investment_pln": total_investment},
        "checks": {"single_string_stc_current": row, "cold_voc": voltage_check,
                   "array_stc_power": power_check, "string_scenario": scenario},
        "qualification": {
            "status": "incomplete",
            "pending": ["variant_specific_vmp_temperature_evidence", "hot_cell_temperature",
                        "mppt_string_allocation", "manufacturer_requirements_and_design_conditions"],
        },
    }
    st.download_button(
        "Pobierz konfigurację projektu (JSON)",
        data=json.dumps(project, default=json_value, ensure_ascii=False, indent=2, allow_nan=False),
        file_name="e2e-solar-project.json", mime="application/json",
    )


with summary:
    blocked = row["stc_current_result"] in ("isc_above_limit", "operating_current_above_limit") or power_check["status"] == "array_power_above_limit" or (
        scenario and (scenario["allocation_status"] in ("current_limit", "empty_voltage_window", "no_integer_allocation")
                     or scenario["power_status"] in ("array_power_above_limit", "tracker_power_above_limit")))
    incomplete = row["stc_current_result"] == "review" or not scenario or scenario["allocation_status"] == "review" or scenario["power_status"] == "review"
    status = "Niespełnione warunki" if blocked else "Dane niepełne" if incomplete else "Wariant do weryfikacji"
    with st.container(border=True):
        a, b, c = st.columns(3)
        array_label = "Brak danych" if costs is None or costs["technical_power_w"] is None or not costs["is_technical_comparable"] else f"{module_count * costs['technical_power_w'] / 1000:.3f} kWp"
        a.metric("Moc instalacji STC", array_label)
        b.metric("Łączny koszt", "Brak wyceny" if total_investment is None else f"{total_investment:,.2f} zł")
        c.metric("Status kontroli", status)
        if blocked:
            st.error("Wykryto niespełnione warunki. Otwórz Kontrole elektryczne i sprawdź wskazane limity.")
        elif incomplete:
            st.info("Do oceny brakuje danych. W Kontrolach elektrycznych znajdziesz parametry wymagające uzupełnienia.")
        else:
            st.info("Obliczono wariant do dalszej weryfikacji. Wynik nie potwierdza pełnej kwalifikacji instalacji.")

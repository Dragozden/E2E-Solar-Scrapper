"""Browse offers, inspect technical evidence and distinguish missing data."""
import pandas as pd
import psycopg
import streamlit as st
from dashboard.db import connection_config, _query_dataframe

st.set_page_config(page_title="Falowniki", layout="wide")
st.title("Katalog falowników")
st.caption("Porównaj oferty, a następnie sprawdź parametry i dokumentację wybranego modelu.")

@st.cache_data(ttl=300)
def catalog():
    with psycopg.connect(**connection_config()) as conn:
        return _query_dataframe(conn, """
            select g.*, c.detail_status, c.extracted_field_count
            from gold.inverter_technical_catalog g
            join gold.inverter_spec_coverage c using(product_id) order by title
        """)

@st.cache_data(ttl=300)
def domain_quality():
    with psycopg.connect(**connection_config()) as conn:
        return _query_dataframe(conn, "select * from gold.inverter_domain_quality order by product_id, domain")

try:
    data = catalog()
except (psycopg.Error, ValueError):
    st.error("Nie udało się odczytać katalogu falowników.")
    st.stop()

filter_col, reviewed_col = st.columns(2)
with filter_col:
    manufacturer = st.selectbox("Producent", ["Wszyscy"] + sorted(data.producer_text.dropna().unique()))
with reviewed_col:
    reviewed = st.checkbox("Z parametrami pilotażowymi", help="Pokazuje oferty z przynajmniej częściowo przejrzaną specyfikacją. Nie oznacza pełnej kwalifikacji do instalacji.")
if manufacturer != "Wszyscy":
    data = data[data.producer_text == manufacturer]
if reviewed:
    data = data[data.manufacturer_model.notna()]
a, b = st.columns(2)
a.metric("Oferty po filtrach", len(data))
b.metric("Z parametrami pilotażowymi", int(data.manufacturer_model.notna().sum()))
offers_tab, specs_tab, coverage_tab = st.tabs(["Oferty", "Parametry i źródła", "Pokrycie danych"])

with offers_tab:
    st.caption("Ceny dotyczą zapisanych obserwacji. Dostępność i parametry wymagają potwierdzenia przed zakupem.")
    offers = data[["title", "producer_text", "price_pln", "collected_at", "availability_hint", "source_url"]].copy()
    offers["availability_hint"] = offers["availability_hint"].map({
        "AVAILABLE": "Dostępny w obserwacji", "UNAVAILABLE": "Niedostępny w obserwacji",
        "UNKNOWN": "Niepotwierdzona",
    }).fillna("Niepotwierdzona")
    st.dataframe(offers.rename(columns={"title": "Produkt", "producer_text": "Producent",
        "price_pln": "Cena [zł]", "collected_at": "Data obserwacji", "availability_hint": "Dostępność",
        "source_url": "Oferta"}), hide_index=True, column_config={
            "Cena [zł]": st.column_config.NumberColumn(format="%.2f"),
            "Oferta": st.column_config.LinkColumn(display_text="Otwórz ofertę"),
        })
    if data.empty:
        st.info("Brak ofert spełniających filtry. Zmień producenta lub wyłącz filtr parametrów pilotażowych.")


def value_label(value, unit=""):
    return "Brak danych" if pd.isna(value) else f"{value:g}{(' ' + unit) if unit else ''}"

with specs_tab:
    if data.empty:
        st.info("Zmień filtry, aby wybrać falownik do sprawdzenia.")
    else:
        labels = dict(zip(data.product_id, data.title))
        selected = st.selectbox("Sprawdź falownik", list(labels), format_func=labels.get, key="catalog_inverter_id")
        spec = data[data.product_id == selected].iloc[0]
        st.subheader(spec.title)
        st.caption("Poniżej są parametry katalogowe i pilotażowo przejrzane dane producenta. Brak danych nie oznacza braku danej funkcji.")
        a, b, c = st.columns(3)
        a.metric("Moc znamionowa AC", value_label(spec.rated_ac_w, "W"))
        b.metric("Liczba faz", value_label(spec.ac_phases))
        c.metric("Liczba MPPT", value_label(spec.mppt_count))
        if pd.isna(spec.manufacturer_model):
            st.info("Specyfikacja tej oferty wymaga przeglądu dokumentacji producenta.")
        else:
            st.write(f"Model producenta: **{spec.manufacturer_model}**")
        parameters = [
            ("Maksymalne napięcie PV", "max_pv_voltage_v", "V"),
            ("Dolna granica MPPT przy pełnym obciążeniu", "full_load_min_v", "V"),
            ("Górna granica MPPT przy pełnym obciążeniu", "full_load_max_v", "V"),
            ("Wejścia stringów na MPPT", "strings_per_mppt", ""),
            ("Limit prądu pojedynczego stringu", "single_string_max_a", "A"),
            ("Limit prądu dwóch stringów na MPPT", "two_string_max_a", "A"),
            ("Limit prądu zwarciowego MPPT", "max_isc_per_mppt_a", "A"),
            ("Graniczna moc wejściowa PV", "max_pv_input_w", "W"),
            ("Graniczna moc jednego MPPT", "max_input_per_mppt_w", "W"),
            ("Zalecana moc modułów", "recommended_max_pv_wp", "Wp"),
        ]
        st.dataframe(pd.DataFrame([{"Parametr": label, "Wartość": value_label(spec[field], unit)}
                                  for label, field, unit in parameters]), hide_index=True)
        if spec.pv_limit_disputed:
            st.warning("Zalecana moc modułów ma sprzeczne źródła i wymaga wyjaśnienia.")
        st.caption("Zalecana moc modułów jest osobnym parametrem od granicznej mocy wejściowej PV.")
        st.subheader("Magazyn energii")
        if pd.isna(spec.battery_supported):
            st.info("Obsługa baterii dla tej oferty jest niepotwierdzona.")
        elif bool(spec.battery_supported):
            st.write("Producent wskazuje obsługę magazynu energii.")
            st.write(f"Modele podane przez producenta: {spec.battery_models}")
            a, b = st.columns(2)
            a.metric("Napięcie baterii", f"{value_label(spec.battery_min_v)}–{value_label(spec.battery_max_v, 'V')}")
            b.metric("Maksymalny prąd baterii", value_label(spec.battery_max_a, "A"))
            st.caption("Dobór baterii wymaga potwierdzenia konfiguracji, oprogramowania i wersji urządzenia. Kalkulator nie symuluje pracy magazynu energii.")
        else:
            st.write("Źródło wskazuje brak obsługi baterii.")
        st.subheader("Dokumentacja i pochodzenie")
        for field, label in [("spec_url", "Specyfikacja producenta"), ("manual_url", "Instrukcja producenta"),
                             ("battery_spec_url", "Źródło parametrów baterii")]:
            if pd.notna(spec[field]):
                st.link_button(label, spec[field])
        with st.expander("Domeny jakości i brakujące pola"):
            try:
                quality = domain_quality()
                quality = quality[quality.product_id == selected].copy()
                domains = {"identity": "Tożsamość i wariant", "ac_output": "Wyjście AC", "dc_input": "Wejście PV",
                           "mppt": "MPPT", "battery": "Bateria", "commercial": "Dane handlowe", "provenance": "Pochodzenie"}
                quality["domain"] = quality["domain"].map(domains)
                quality["coverage_status"] = quality["coverage_status"].map({
                    "fields_present": "Pola obecne", "partial_fields": "Część pól", "unreviewed": "Do przeglądu"})
                st.dataframe(quality[["domain", "coverage_status", "fields_present", "field_count", "missing_fields"]].rename(columns={
                    "domain": "Domena", "coverage_status": "Pokrycie", "fields_present": "Pola obecne",
                    "field_count": "Sprawdzane pola", "missing_fields": "Braki do weryfikacji"}), hide_index=True)
                st.caption("Obecność pól nie potwierdza pełnej kwalifikacji urządzenia do projektu instalacji.")
            except (psycopg.Error, ValueError):
                st.info("Raport domen jakości jest chwilowo niedostępny.")

with coverage_tab:
    st.subheader("Pokrycie danych do projektowania")
    st.caption("Zestawienie dotyczy całego katalogu. Obecność wartości nie potwierdza jeszcze zgodności urządzenia z projektem ani wersją sprzętową.")

    @st.cache_data(ttl=300)
    def electrical_coverage():
        with psycopg.connect(**connection_config()) as conn:
            return _query_dataframe(conn, """
                select parameter, catalog_offers, offers_with_usable_values, offers_to_review
                from gold.pv_electrical_input_coverage where equipment='inverter'
                order by parameter
            """)

    try:
        coverage = electrical_coverage()
    except (psycopg.Error, ValueError):
        st.info("Raport pokrycia danych jest chwilowo niedostępny.")
    else:
        names = {
            "full_load_mppt_window": "Zakres MPPT przy pełnym obciążeniu",
            "single_string_current_limits": "Limity prądów pojedynczego stringu",
            "recommended_pv_power": "Zalecana moc modułów",
            "max_dc_voltage": "Maksymalne napięcie DC",
            "mppt_count": "Liczba MPPT",
            "hard_array_power": "Graniczna moc wejściowa PV",
            "hard_tracker_power": "Graniczna moc jednego MPPT",
        }
        coverage["parameter"] = coverage["parameter"].map(lambda value: names.get(value, value))
        st.dataframe(coverage.rename(columns={
            "parameter": "Parametr", "catalog_offers": "Oferty w katalogu",
            "offers_with_usable_values": "Z poprawnymi wartościami", "offers_to_review": "Do uzupełnienia lub weryfikacji",
        }), hide_index=True)
        st.caption("Zalecana moc modułów i graniczna moc wejściowa są osobnymi parametrami. Pełny dobór stringów wymaga także danych panelu i temperatur projektowych.")

"""Current catalog observations and reviewed inverter specifications."""
import psycopg
import streamlit as st
from dashboard.db import connection_config, _query_dataframe

st.set_page_config(page_title="Falowniki", layout="wide")
st.title("Katalog falowników")

@st.cache_data(ttl=300)
def catalog():
    with psycopg.connect(**connection_config()) as conn:
        return _query_dataframe(conn, """
            select title, producer_text, price_pln, collected_at, availability_hint,
                   specification_status, manufacturer_model, rated_ac_w, mppt_count,
                   single_string_max_a, max_isc_per_mppt_a, g.source_url, c.detail_status, c.extracted_field_count
            from gold.inverter_technical_catalog g join gold.inverter_spec_coverage c using(product_id) order by title
        """)

try:
    data = catalog()
except (psycopg.Error, ValueError):
    st.error("Nie udało się odczytać katalogu falowników.")
    st.stop()

manufacturer = st.selectbox("Producent", ["Wszyscy"] + sorted(data.producer_text.dropna().unique()))
reviewed = st.checkbox("Z parametrami pilotażowymi")
if manufacturer != "Wszyscy":
    data = data[data.producer_text == manufacturer]
if reviewed:
    data = data[data.manufacturer_model.notna()]
st.metric("Liczba ofert", len(data))
st.caption("Cena pochodzi z ostatniej obserwacji katalogu. UNKNOWN oznacza niepotwierdzoną dostępność. Parametry pilotażowe wymagają kwalifikacji do projektu instalacji.")
st.dataframe(data.rename(columns={"title":"Produkt","producer_text":"Producent","price_pln":"Cena [zł]",
    "collected_at":"Data obserwacji","availability_hint":"Dostępność","specification_status":"Stan specyfikacji",
    "manufacturer_model":"Model","rated_ac_w":"Moc AC [W]","mppt_count":"Liczba MPPT",
    "single_string_max_a":"Prąd wejścia [A]","max_isc_per_mppt_a":"Isc na MPPT [A]","source_url":"Oferta","detail_status":"Odczyt strony","extracted_field_count":"Odczytane pola"}),
    hide_index=True, column_config={"Oferta":st.column_config.LinkColumn("Oferta")})

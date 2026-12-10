"""Application navigation ordered around catalog exploration and PV design."""
import streamlit as st

st.set_page_config(page_title="E2E Solar", page_icon="☀️", layout="wide")

page = st.navigation({
    "Katalog i rynek": [
        st.Page("market.py", title="Rynek paneli", icon=":material/solar_power:", default=True),
        st.Page("pages/2_Falowniki.py", title="Falowniki", icon=":material/electrical_services:"),
    ],
    "Projekt instalacji": [
        st.Page("pages/3_Projektant_PV.py", title="1. Projektant PV", icon=":material/design_services:"),
        st.Page("pages/1_Opłacalność_PV.py", title="2. Opłacalność", icon=":material/payments:"),
    ],
})
page.run()

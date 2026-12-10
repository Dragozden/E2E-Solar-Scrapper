"""Interactive scenario calculator for the existing Streamlit dashboard."""
import json
import pandas as pd
import streamlit as st

from dashboard.pv_economics import annual_yield_from_report, project_cash_flows, yield_report_project_match

st.set_page_config(page_title="Opłacalność PV", layout="wide")
st.title("Opłacalność instalacji PV")
st.caption("Oszacuj zwrot inwestycji na podstawie produkcji, kosztów i sposobu wykorzystania energii. Wartości startowe są przykładowe.")

context = st.session_state.get("design_cost_context")
if context:
    st.write(f"**Wybrana konfiguracja:** {context['module_count']} × {context['panel']}; falownik {context['inverter']}.")
    st.caption(f"Przekazana wycena: {context['investment_pln']:,.2f} zł, w tym pozostałe koszty {context['extra_cost_pln']:,.2f} zł.")
    st.info("Wprowadź produkcję AC lub wczytaj raport symulacji dla wybranej konfiguracji. Domyślna produkcja dotyczy referencyjnej instalacji 10 kWp w Warszawie.")

st.session_state.setdefault("production_kwh", 11339.298)
st.session_state.setdefault("investment_pln", 40000.0)
summary = st.container()
st.subheader("Założenia analizy")
with st.expander("Wczytaj produkcję z raportu symulacji"):
    uploaded = st.file_uploader("Raport rocznej symulacji uzysku", type=["json"])
    if uploaded is not None:
        try:
            payload = uploaded.getvalue()
            if len(payload) > 2 * 1024 * 1024:
                raise ValueError("Report exceeds 2 MiB")
            report = json.loads(payload)
            production_from_report = annual_yield_from_report(report)
        except (ValueError, KeyError, TypeError, IndexError, OverflowError, UnicodeError):
            st.error("Raport wymaga 12 kompletnych miesięcy i zgodnej rocznej sumy energii AC.")
            st.stop()
        if context:
            match = yield_report_project_match(report, context)
            if match == "mismatch":
                st.error("Raport dotyczy innych urządzeń lub innej liczby modułów niż przekazana konfiguracja.")
                st.stop()
            if match == "unlinked":
                st.warning("Raport nie zawiera powiązania z urządzeniami. Zgodność z konfiguracją wymaga ręcznego sprawdzenia.")
            else:
                st.caption("Urządzenia i liczba modułów w raporcie odpowiadają przekazanej konfiguracji.")
        if st.session_state.get("yield_report_bytes") != payload:
            st.session_state["production_kwh"] = float(production_from_report)
            st.session_state["yield_report_bytes"] = payload
        st.caption(f"Produkcja AC z raportu: {production_from_report:,.3f} kWh.")

left, right = st.columns(2)
with left:
    st.markdown("#### Produkcja i wykorzystanie energii")
    production = st.number_input("Roczna produkcja AC [kWh]", min_value=0.0, format="%.3f", key="production_kwh")
    if uploaded is not None and production == float(production_from_report):
        st.caption("Produkcja pochodzi z aktualnie wczytanego raportu symulacji.")
    elif uploaded is None and production == 11339.298:
        st.caption("Przykład: instalacja 10 kWp, Warszawa, dane pogodowe z 2023 r. Wprowadź uzysk dla swojego projektu.")
    else:
        st.caption("Produkcja jest wartością scenariusza w formularzu. Sprawdź jej zgodność z wybranymi urządzeniami.")
    self_use = st.slider("Autokonsumpcja [%]", 0, 100, 40, help="Część wyprodukowanej energii zużywana na miejscu. Reszta trafia do sieci.")
    avoided = st.number_input("Wartość unikniętego zakupu [zł/kWh]", min_value=0.0, value=1.0)
    export = st.number_input("Cena eksportu [zł/kWh]", value=0.30)
with right:
    st.markdown("#### Inwestycja i utrzymanie")
    if "pending_investment_pln" in st.session_state:
        st.session_state["investment_pln"] = st.session_state.pop("pending_investment_pln")
    investment = st.number_input("Koszt instalacji [zł]", min_value=0.01, key="investment_pln")
    upkeep = st.number_input("Roczne koszty utrzymania [zł]", min_value=0.0, value=400.0)
    years = st.number_input("Okres analizy [lata]", 1, 100, 20)

with st.expander("Założenia długoterminowe"):
    discount_col, degradation_col = st.columns(2)
    with discount_col:
        discount = st.number_input("Realna stopa dyskontowa [%]", min_value=0.0, value=5.0,
                                   help="Stopa służy do obliczenia dzisiejszej wartości przyszłych przepływów w cenach realnych.")
    with degradation_col:
        degradation = st.number_input("Roczny spadek produkcji [%]", 0.0, 100.0, 0.5)

result = project_cash_flows(annual_ac_kwh=production, self_use_fraction=self_use / 100,
                            avoided_pln_kwh=avoided, export_pln_kwh=export, investment_pln=investment,
                            annual_cost_pln=upkeep, years=years, discount_rate=discount / 100,
                            degradation_rate=degradation / 100)
payback = result["simple_payback_years"]
with summary:
    with st.container(border=True):
        st.subheader("Wynik scenariusza")
        a, b, c = st.columns(3)
        a.metric("Prosty okres zwrotu", "Brak w okresie analizy" if payback is None else f"{payback:.2f} lat")
        b.metric("Wartość bieżąca netto", f"{result['npv_pln']:,.0f} zł",
                 help="Suma zdyskontowanych przepływów po odjęciu kosztu inwestycji.")
        c.metric("ROI w okresie analizy", f"{100 * result['horizon_roi']:.1f}%",
                 help="Łączny przepływ netto po kosztach inwestycji, podzielony przez koszt początkowy.")
        st.caption(f"Założona produkcja: {production:,.3f} kWh/rok · inwestycja: {investment:,.2f} zł · okres: {years} lat.")
        st.caption("Model przyjmuje stałe ceny realne. Pomija podatki, finansowanie, dotacje i wymiany urządzeń.")

flows = pd.DataFrame(result["years"]).set_index("year")
flows.index.name = "Rok"
overview_tab, flows_tab = st.tabs(["Przebieg zwrotu", "Przepływy roczne"])
with overview_tab:
    st.subheader("Skumulowany przepływ pieniężny")
    st.caption("Wartości ujemne oznaczają, że inwestycja jeszcze się nie zwróciła w tym scenariuszu.")
    st.line_chart(flows["cumulative_pln"].rename("Skumulowany przepływ [zł]"))
with flows_tab:
    st.caption("Rozbicie przychodów, oszczędności i przepływu netto w każdym roku analizy.")
    st.dataframe(flows.rename(columns={"self_use_kwh":"Autokonsumpcja [kWh]", "export_kwh":"Eksport [kWh]",
        "savings_pln":"Oszczędność [zł]", "export_revenue_pln":"Przychód z eksportu [zł]",
        "net_pln":"Przepływ netto [zł]", "cumulative_pln":"Narastająco [zł]"}))

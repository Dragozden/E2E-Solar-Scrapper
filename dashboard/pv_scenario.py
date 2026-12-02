"""Render the same dbt scenario macros for parameter-bound read-only queries."""
from functools import lru_cache
from pathlib import Path
from jinja2 import Environment, StrictUndefined

MACROS = ("pv_cold_voltage.sql", "pv_mppt_lengths.sql", "pv_tracker_allocation.sql",
          "pv_allocation_power.sql", "pv_string_scenario.sql")
MODELS = {name: "gold." + name for name in (
    "panel_technical_comparison", "inverter_technical_catalog", "pv_single_string_current_screen")}


@lru_cache(maxsize=1)
def scenario_query():
    root = Path(__file__).resolve().parents[1] / "dbt/solar_dbt/macros"
    code = "\n".join((root / name).read_text(encoding="utf-8") for name in MACROS)
    source = """
with scenarios as (
    select %(panel_url)s::text as panel_url, %(inverter_id)s::text as inverter_id,
           %(module_count)s::numeric as module_count, %(cold_cell_c)s::numeric as cold_cell_c,
           %(hot_cell_c)s::numeric as hot_cell_c, %(beta_vmp_pct_c)s::numeric as beta_vmp_pct_c,
           %(evidence_model)s::text as evidence_model, %(evidence_url)s::text as evidence_url
)
select * from ({{ pv_string_scenario('scenarios') }}) scenario
"""
    env = Environment(undefined=StrictUndefined)
    env.globals["ref"] = MODELS.__getitem__
    return env.from_string(code + source).render()

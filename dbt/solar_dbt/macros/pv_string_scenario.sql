-- scenarios supplies panel_url, inverter_id, module_count, cold_cell_c, hot_cell_c,
-- beta_vmp_pct_c, evidence_model and evidence_url (nullable for incomplete evidence).
{% macro pv_string_scenario(scenarios) %}
with catalog_inputs as (
    select s.panel_url, s.inverter_id, s.module_count, s.cold_cell_c, s.hot_cell_c,
           s.evidence_url, p.model, p.vmp_v, i.mppt_count, i.full_load_min_v, i.full_load_max_v,
           c.stc_current_result, p.technical_power_w as module_power_w,
           i.max_pv_input_w, i.max_input_per_mppt_w,
           case when p.model = s.evidence_model and nullif(trim(s.evidence_url), '') is not null
                then s.beta_vmp_pct_c end as beta_vmp_pct_c,
           {{ pv_cold_module_voc('p.voc_v', 'p.temp_coeff_voc_pct_c', 's.cold_cell_c') }} as cold_voc_v,
           case when p.max_system_voltage_v > 0 and i.max_pv_voltage_v > 0
                then least(p.max_system_voltage_v, i.max_pv_voltage_v) end as voltage_ceiling_v
    from {{ scenarios }} s
    left join {{ ref('panel_technical_comparison') }} p on p.source_url = s.panel_url
    left join {{ ref('inverter_technical_catalog') }} i on i.product_id = s.inverter_id
    left join {{ ref('pv_single_string_current_screen') }} c
      on c.panel_url = s.panel_url and c.inverter_id = s.inverter_id
), voltage_inputs as (
    select catalog_inputs.*, floor(voltage_ceiling_v / nullif(cold_voc_v, 0)) as max_modules_by_voc
    from catalog_inputs
), lengths as ({{ pv_mppt_lengths('voltage_inputs') }}),
allocated as (
    {{ pv_tracker_allocation('lengths', "least(max_modules, floor(max_input_per_mppt_w::numeric / nullif(module_power_w, 0)))") }}
)
select * from ({{ pv_allocation_power('allocated') }}) power_assessment
{% endmacro %}

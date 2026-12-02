{% macro pv_cold_module_voc(voc, beta_pct, cell_c) -%}
case when ({{ voc }}) > 0 and ({{ beta_pct }}) < 0
          and ({{ cell_c }}) > -273.15 and ({{ cell_c }}) <= 25
     then ({{ voc }})::numeric * (1 + ({{ beta_pct }})::numeric * (({{ cell_c }})::numeric - 25) / 100)
end
{%- endmacro %}

{% macro pv_cold_voltage_screen(cell_c) %}
with inputs as (
    select c.panel_url, c.inverter_id, c.stc_current_result,
           ({{ cell_c }})::numeric as min_cell_temperature_c,
           {{ pv_cold_module_voc('p.voc_v', 'p.temp_coeff_voc_pct_c', cell_c) }} as cold_module_voc_v,
           case when p.max_system_voltage_v > 0 and i.max_pv_voltage_v > 0
                then least(p.max_system_voltage_v, i.max_pv_voltage_v) end as voltage_ceiling_v
    from {{ ref('pv_single_string_current_screen') }} c
    join {{ ref('panel_technical_comparison') }} p on p.source_url = c.panel_url
    join {{ ref('inverter_technical_catalog') }} i on i.product_id = c.inverter_id
    where p.is_technical_comparable
)
select inputs.*, floor(voltage_ceiling_v::numeric / nullif(cold_module_voc_v, 0)) as max_modules_by_voc
from inputs
{% endmacro %}

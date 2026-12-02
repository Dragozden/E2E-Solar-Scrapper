-- Input relation: one row per scenario and pair, with a variant-specific
-- Vmp coefficient in percent per degree C and the existing cold Voc cap.
{% macro pv_mppt_lengths(inputs) %}
with corrected as (
    select s.*,
           vmp_v * (1 + beta_vmp_pct_c * (hot_cell_c - 25) / 100.0) as hot_vmp_v,
           vmp_v * (1 + beta_vmp_pct_c * (cold_cell_c - 25) / 100.0) as cold_vmp_v
    from {{ inputs }} s
), bounds as (
    select corrected.*,
           case when hot_vmp_v > 0 and cold_vmp_v >= hot_vmp_v
                     and vmp_v > 0 and beta_vmp_pct_c < 0 and hot_cell_c >= cold_cell_c
                     and cold_cell_c > -273.15 and cold_cell_c <= 25
                     and full_load_min_v > 0 and full_load_max_v >= full_load_min_v
                     and max_modules_by_voc >= 0
                then ceil(full_load_min_v::numeric / hot_vmp_v) end as min_modules,
           case when cold_vmp_v > 0 and max_modules_by_voc is not null
                then least(floor(full_load_max_v::numeric / cold_vmp_v), max_modules_by_voc)
           end as upper_bound
    from corrected
)
select bounds.*, case when min_modules is not null then upper_bound end as max_modules,
       case when min_modules is null then 'review'
            when min_modules > upper_bound then 'empty_voltage_window'
            else 'voltage_window' end as voltage_status
from bounds
{% endmacro %}

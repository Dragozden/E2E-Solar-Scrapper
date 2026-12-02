-- STC nameplate power check for a supplied allocation of identical modules.
{% macro pv_allocation_power(inputs) %}
with allocation_totals as (
    select s.*, a.total_modules, a.largest_string, a.invalid_count
    from {{ inputs }} s
    cross join lateral (
        select sum(n) as total_modules, max(n) as largest_string,
               count(*) filter(where n is null or n <= 0 or n <> trunc(n)) as invalid_count
        from unnest(s.modules_per_active_tracker) n
    ) a
)
select allocation_totals.*,
       total_modules * module_power_w as array_power_w,
       largest_string * module_power_w as largest_tracker_power_w,
       case when module_power_w is null or module_power_w <= 0 or module_count is null
                     or module_count <= 0 or module_count <> trunc(module_count)
                     or total_modules is distinct from module_count
                     or invalid_count > 0 then 'review'
            when max_pv_input_w <= 0 or max_input_per_mppt_w <= 0 then 'review'
            when total_modules * module_power_w > max_pv_input_w then 'array_power_above_limit'
            when largest_string * module_power_w > max_input_per_mppt_w then 'tracker_power_above_limit'
            when max_pv_input_w is null or max_input_per_mppt_w is null then 'review'
            else 'within_stc_power_limits' end as power_status
from allocation_totals
{% endmacro %}

-- Identical modules and independent, equally rated trackers, one string per used tracker.
-- Choose the fewest active trackers and balance lengths to within one module.
{% macro pv_tracker_allocation(inputs, max_length_expression="max_modules") %}
with candidates as (
    select s.*,
           case when module_count > 0 and module_count = trunc(module_count)
                     and min_modules >= 1 and min_modules = trunc(min_modules)
                     and max_modules >= min_modules and max_modules = trunc(max_modules)
                     and ({{ max_length_expression }}) > 0
                     and ({{ max_length_expression }}) = trunc({{ max_length_expression }})
                then ceil(module_count::numeric / nullif(({{ max_length_expression }}), 0)) end as needed_trackers
    from {{ inputs }} s
), assessed as (
    select candidates.*,
           case when voltage_status = 'review' or voltage_status is null
                     or stc_current_result is null or stc_current_result = 'review'
                     or module_count is null or module_count <= 0 or module_count <> trunc(module_count)
                     or mppt_count is null or mppt_count < 1 or mppt_count <> trunc(mppt_count) then 'review'
                when voltage_status = 'empty_voltage_window' then 'empty_voltage_window'
                when stc_current_result in ('isc_above_limit','operating_current_above_limit') then 'current_limit'
                when voltage_status <> 'voltage_window' or stc_current_result <> 'within_stc_current_limits'
                     or needed_trackers is null then 'review'
                when needed_trackers > mppt_count or module_count < needed_trackers * min_modules
                     then 'no_integer_allocation'
                else 'candidate' end as allocation_status
    from candidates
)
select assessed.*, case when allocation_status = 'candidate' then
    array(select floor(module_count::numeric / needed_trackers)::integer
                 + case when tracker <= mod(module_count, needed_trackers) then 1 else 0 end
          from generate_series(1, needed_trackers::integer) as tracker order by tracker)
    end as modules_per_active_tracker
from assessed
{% endmacro %}

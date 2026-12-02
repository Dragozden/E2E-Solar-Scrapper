with samples(module_count, mppt_count, min_modules, max_modules, voltage_status, stc_current_result,
             expected_status, expected_lengths) as (values
 (19,2,10,20,'voltage_window','within_stc_current_limits','candidate',array[19]),
 (21,2,10,20,'voltage_window','within_stc_current_limits','candidate',array[11,10]),
 (40,2,10,20,'voltage_window','within_stc_current_limits','candidate',array[20,20]),
 (41,2,10,20,'voltage_window','within_stc_current_limits','no_integer_allocation',null),
 (19,2,10,18,'voltage_window','within_stc_current_limits','no_integer_allocation',null),
 (21,2,null,null,'review','within_stc_current_limits','review',null),
 (21,2,10,20,'voltage_window','isc_above_limit','current_limit',null),
 (21,2,11,10,'empty_voltage_window','within_stc_current_limits','empty_voltage_window',null)
), actual as ({{ pv_tracker_allocation('samples') }})
select * from actual where (allocation_status, modules_per_active_tracker)
    is distinct from (expected_status, expected_lengths)

with samples as (
    select 6 as module_count, 2 as mppt_count, 3 as min_modules, 20 as max_modules,
           'voltage_window' as voltage_status, 'within_stc_current_limits' as stc_current_result,
           650 as module_power_w, 4500 as max_pv_input_w, 3000 as max_input_per_mppt_w
), allocated as (
    {{ pv_tracker_allocation('samples', "least(max_modules, floor(max_input_per_mppt_w::numeric / module_power_w))") }}
), assessed as ({{ pv_allocation_power('allocated') }})
select * from assessed
where allocation_status <> 'candidate' or modules_per_active_tracker <> array[3,3]
   or power_status <> 'within_stc_power_limits'

with samples as (
    select 6 as module_count, 2 as mppt_count, 3 as min_modules, 20 as max_modules,
           'voltage_window' as voltage_status, 'within_stc_current_limits' as stc_current_result,
           cap as effective_cap
    from (values (0), (-1), (null::numeric), (2.5)) v(cap)
), allocated as ({{ pv_tracker_allocation('samples', 'effective_cap') }})
select * from allocated where allocation_status <> 'review' or modules_per_active_tracker is not null

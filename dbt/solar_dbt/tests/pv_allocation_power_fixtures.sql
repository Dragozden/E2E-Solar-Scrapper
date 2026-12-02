with samples(module_count,module_power_w,modules_per_active_tracker,max_pv_input_w,
             max_input_per_mppt_w,expected_status) as (values
 (6,650,array[3,3],4500,3000,'within_stc_power_limits'),
 (6,null,array[3,3],4500,3000,'review'),
 (6,0,array[3,3],4500,3000,'review'),
 (6,650,array[6],4500,3000,'tracker_power_above_limit'),
 (8,650,array[4,4],4500,3000,'array_power_above_limit'),
 (6,650,array[3,3],3900,1950,'within_stc_power_limits'),
 (6,650,array[3,3],null,3000,'review'),
 (6,650,array[3,null],4500,3000,'review'),
 (6,650,array[2,3],4500,3000,'review'),
 (6,650,array[3,3],4500,null,'review'),
 (6,650,null::integer[],4500,3000,'review')
), evaluated as ({{ pv_allocation_power('samples') }})
select * from evaluated where power_status is distinct from expected_status

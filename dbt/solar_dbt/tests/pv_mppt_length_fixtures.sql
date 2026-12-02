with samples(vmp_v,beta_vmp_pct_c,cold_cell_c,hot_cell_c,full_load_min_v,
             full_load_max_v,max_modules_by_voc,expected_min,expected_max,expected_status) as (values
    (40,-0.25,-15,65,360,880,21,10,20,'voltage_window'),
    (40,-0.25,-15,65,361,880,10,11,10,'empty_voltage_window'),
    (40,-0.25,-15,65,360,880,15,10,15,'voltage_window'),
    (40,null,-15,65,360,880,21,null,null,'review'),
    (40,-0.25,-15,65,360,880,null,null,null,'review')
), evaluated as ({{ pv_mppt_lengths('samples') }})
select * from evaluated where (min_modules,max_modules,voltage_status)
    is distinct from (expected_min,expected_max,expected_status)

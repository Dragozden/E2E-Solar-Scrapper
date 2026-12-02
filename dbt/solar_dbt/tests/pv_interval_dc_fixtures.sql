with samples(array_power_stc_w,effective_irradiance_w_m2,cell_c,temp_coeff_pmax_pct_c,
             interval_hours,expected_w,expected_kwh) as (values
 (10000,1000,25,-0.4,1,10000,10), (10000,800,50,-0.4,0.25,7200,1.8),
 (10000,1000,0,-0.4,1,11000,11), (10000,0,null,null,1,0,0),
 (10000,null,25,-0.4,1,null,null), (10000,800,null,-0.4,1,null,null),
 (10000,800,25,null,1,null,null), (10000,-1,25,-0.4,1,null,null),
 (10000,800,25,-0.4,0,null,null)
), actual as ({{ pv_interval_dc('samples') }})
select * from actual where (dc_power_w,dc_energy_kwh) is distinct from (expected_w,expected_kwh)

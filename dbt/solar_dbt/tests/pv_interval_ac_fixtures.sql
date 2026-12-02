with samples(array_power_stc_w,effective_irradiance_w_m2,cell_c,temp_coeff_pmax_pct_c,
             interval_hours,rated_ac_w,nominal_efficiency,expected_w) as (values
 (10000,1000,25,-0.4,1,9600,0.96,9600),
 (10000,1200,25,-0.4,0.25,9600,0.96,9600),
 (10000,500,25,-0.4,0.5,9600,0.96,4810.957767),
 (10000,1,25,-0.4,1,9600,0.96,0),
 (10000,0,null,null,1,9600,0.96,0),
 (10000,null,25,-0.4,1,9600,0.96,null),
 (10000,1000,25,-0.4,1,9600,null,null)
), dc as ({{ pv_interval_dc('samples') }}),
ac as ({{ pv_interval_ac('dc') }})
select * from ac where round(ac_power_w, 6) is distinct from expected_w
    or round(ac_energy_kwh, 6) is distinct from round(expected_w * interval_hours / 1000, 6)

select * from {{ ref('inverter_pilot_specs') }}
where (ac_phases is not null and ac_phases not in (1,3))
   or (strings_per_mppt is not null and (strings_per_mppt <= 0 or strings_per_mppt <> trunc(strings_per_mppt)))
   or (strings_per_mppt is not null and (mppt_count is null or mppt_count <= 0 or mppt_count <> trunc(mppt_count)))

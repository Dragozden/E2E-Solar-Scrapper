select * from {{ ref('inverter_pilot_specs') }}
where (battery_min_v is not null and battery_min_v <= 0)
   or (battery_max_v is not null and battery_max_v <= 0)
   or (battery_max_a is not null and battery_max_a <= 0)
   or (battery_min_v is not null and battery_max_v is not null and battery_max_v <= battery_min_v)
   or (battery_supported is not true and (battery_min_v is not null or battery_max_v is not null
        or battery_max_a is not null or nullif(trim(battery_models), '') is not null))

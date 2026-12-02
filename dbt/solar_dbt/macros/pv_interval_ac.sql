-- PVWatts inverter curve; rated_ac_w and nominal_efficiency are scenario inputs.
-- https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.inverter.pvwatts.html
{% macro pv_interval_ac(inputs) %}
with load_ratio as (
    select s.*, dc_power_w * nominal_efficiency::numeric / nullif(rated_ac_w, 0) as dc_load_ratio
    from {{ inputs }} s
), converted as (
    select load_ratio.*,
           case when interval_hours > 0 and rated_ac_w > 0 and nominal_efficiency > 0
                     and nominal_efficiency <= 1 and dc_power_w >= 0 then
                case when dc_power_w = 0 then 0 else
                    greatest(0, least(rated_ac_w, dc_power_w * nominal_efficiency / 0.9637 *
                        (0.9858 - 0.0162 * dc_load_ratio - 0.0059 / nullif(dc_load_ratio, 0))))
                end
           end as ac_power_w
    from load_ratio
)
select converted.*, ac_power_w * interval_hours::numeric / 1000 as ac_energy_kwh
from converted
{% endmacro %}

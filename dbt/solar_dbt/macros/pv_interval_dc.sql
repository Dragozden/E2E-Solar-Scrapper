-- PVWatts v5 DC. Inputs describe a constant-condition time step.
-- https://pvlib-python.readthedocs.io/en/stable/reference/generated/pvlib.pvsystem.pvwatts_dc.html
{% macro pv_interval_dc(inputs) %}
with dc_inputs as (
    select s.*, 1 + temp_coeff_pmax_pct_c::numeric / 100 * (cell_c - 25) as temperature_factor
    from {{ inputs }} s
), dc_output as (
    select dc_inputs.*,
           case when array_power_stc_w > 0 and interval_hours > 0 and effective_irradiance_w_m2 = 0 then 0
                when array_power_stc_w > 0 and interval_hours > 0 and effective_irradiance_w_m2 > 0
                     and cell_c > -273.15 and temperature_factor > 0
                then array_power_stc_w * effective_irradiance_w_m2::numeric / 1000 * temperature_factor
           end as dc_power_w
    from dc_inputs
)
select dc_output.*, dc_power_w * interval_hours::numeric / 1000 as dc_energy_kwh
from dc_output
{% endmacro %}

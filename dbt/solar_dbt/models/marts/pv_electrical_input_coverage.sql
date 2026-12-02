-- Count usable measurements per field before selecting a pair for electrical checks.
with panels as (
    select * from {{ ref('panel_technical_comparison') }}
), inverters as (
    select * from {{ ref('inverter_technical_catalog') }}
), measurements as (
    select 'panel' as equipment, p.source_url as offer, f.parameter, f.usable
    from panels p
    cross join lateral (values
        ('stc_voltage_pair', p.voc_v > p.vmp_v and p.vmp_v > 0),
        ('stc_current_pair', p.isc_a >= p.imp_a and p.imp_a > 0),
        ('voc_temperature_coefficient', p.temp_coeff_voc_pct_c < 0),
        ('module_system_voltage', p.max_system_voltage_v > 0)
    ) f(parameter, usable)
    union all
    select 'inverter', i.product_id, f.parameter, f.usable
    from inverters i
    cross join lateral (values
        ('full_load_mppt_window', i.full_load_min_v > 0 and i.full_load_max_v > i.full_load_min_v
            and i.max_pv_voltage_v >= i.full_load_max_v),
        ('single_string_current_limits', i.single_string_max_a > 0 and i.max_isc_per_mppt_a >= i.single_string_max_a),
        ('max_dc_voltage', i.max_pv_voltage_v > 0),
        ('mppt_count', i.mppt_count > 0 and i.mppt_count = trunc(i.mppt_count)),
        ('hard_array_power', i.max_pv_input_w > 0),
        ('hard_tracker_power', i.max_input_per_mppt_w > 0),
        ('recommended_pv_power', i.recommended_max_pv_wp > 0 and i.pv_limit_disputed is false)
    ) f(parameter, usable)
)
select equipment, parameter, count(*) as catalog_offers,
       count(*) filter (where usable is true) as offers_with_usable_values,
       count(*) filter (where usable is not true) as offers_to_review
from measurements
group by equipment, parameter

-- Extraction coverage for explicitly named parameter groups.
select g.product_id, g.source_url, c.spec_id, d.parameter_group,
       d.has_values is true as has_values,
       case when c.spec_id is null then 'no_snapshot'
            when s.page_title is distinct from g.title then 'identity_review'
            when d.has_values is true then 'extracted'
            else 'missing_values' end as extraction_status
from {{ ref('inverter_technical_catalog') }} g
join {{ ref('inverter_spec_coverage') }} c using(product_id)
left join {{ ref('stg_inverter_specs') }} s on s.spec_id = c.spec_id
cross join lateral (values
    ('ac_power', s.extracted_values ? 'rated_ac_w'),
    ('dc_voltage', s.extracted_values ?& array['max_pv_voltage_v','start_v']),
    ('mppt_current', (s.extracted_values ? 'max_input_per_mppt_a'
                      or s.extracted_values ? 'max_input_by_string_count_a')
                     and s.extracted_values ? 'max_isc_per_mppt_a'),
    ('mppt_topology', s.extracted_values ? 'mppt_inputs'),
    ('full_load_voltage', s.extracted_values ? 'full_load_mppt_range_v')
) d(parameter_group, has_values)

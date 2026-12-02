-- One row per extracted scalar and historical snapshot.
select s.spec_id, s.source_url, s.html_sha256, s.parser_version, s.imported_at,
       g.product_id, f.field, f.pilot_value, f.detail_text,
       case when s.page_title is distinct from g.title or g.product_id is null then 'identity_review'
            when not (f.detail_text ~ '^[0-9]+([.][0-9]+)?$') or f.detail_text is null then 'detail_missing'
            when f.pilot_value is null then 'pilot_missing'
            when f.detail_text::numeric = f.pilot_value then 'agrees'
            else 'conflict' end as comparison_status
from {{ ref('stg_inverter_specs') }} s
left join {{ ref('inverter_technical_catalog') }} g on g.source_url = s.source_url
cross join lateral (values
    ('rated_ac_w', g.rated_ac_w, s.extracted_values->>'rated_ac_w'),
    ('recommended_max_pv_wp', g.recommended_max_pv_wp, s.extracted_values->>'recommended_max_pv_wp'),
    ('max_pv_voltage_v', g.max_pv_voltage_v, s.extracted_values->>'max_pv_voltage_v'),
    ('max_input_per_mppt_a', g.single_string_max_a, coalesce(s.extracted_values->>'max_input_per_mppt_a', s.extracted_values->'max_input_by_string_count_a'->>'1')),
    ('max_input_two_strings_a', g.two_string_max_a, s.extracted_values->'max_input_by_string_count_a'->>'2'),
    ('full_load_min_v', g.full_load_min_v, s.extracted_values->'full_load_mppt_range_v'->>0),
    ('full_load_max_v', g.full_load_max_v, s.extracted_values->'full_load_mppt_range_v'->>1),
    ('max_isc_per_mppt_a', g.max_isc_per_mppt_a, s.extracted_values->>'max_isc_per_mppt_a')
) f(field, pilot_value, detail_text)

select offers.product_id, offers.run_id, offers.collected_at, offers.full_catalog,
       offers.observed_categories, offers.observation_count, offers.title, offers.source_url,
       offers.producer_text, offers.availability_hint, offers.has_conflict,
       specs.manufacturer_model, specs.rated_ac_w, specs.recommended_max_pv_wp,
       specs.pv_limit_disputed, specs.max_pv_voltage_v, specs.mppt_count,
       specs.full_load_min_v, specs.full_load_max_v, specs.single_string_max_a,
       specs.two_string_max_a, specs.max_isc_per_mppt_a, specs.spec_url, specs.manual_url,
       case when specs.product_id is null then 'unreviewed'
            when specs.pv_limit_disputed then 'pilot_with_conflict'
            else 'pilot_review' end as specification_status,
       offers.currency, offers.price_conflict,
       case when offers.currency = 'PLN' and not offers.price_conflict
                 and offers.price_text ~ '^[0-9]{1,10}([.][0-9]{1,2})?$'
            then nullif(offers.price_text::numeric, 0) end as price_pln,
       specs.max_pv_input_w, specs.max_input_per_mppt_w, specs.ac_phases, specs.strings_per_mppt,
       specs.battery_supported, specs.battery_min_v, specs.battery_max_v, specs.battery_max_a,
       specs.battery_models, specs.battery_spec_url
from {{ ref('stg_inverter_offers') }} as offers
left join {{ ref('inverter_pilot_specs') }} as specs
  on specs.product_id::text = offers.product_id
 and specs.identity_sha256 = encode(sha256(convert_to(
     offers.title || chr(31) || offers.source_url || chr(31) || offers.producer_text,
     'UTF8')), 'hex')

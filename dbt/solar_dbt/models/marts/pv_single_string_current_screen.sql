-- Direct DC input, one string, module STC currents only.
with pairs as (
    select p.source_url as panel_url, i.product_id as inverter_id,
           p.is_technical_comparable, p.imp_a, p.isc_a,
           i.single_string_max_a, i.max_isc_per_mppt_a,
           array_remove(array[
               case when not p.is_technical_comparable then 'panel_quality' end,
               case when p.imp_a is null then 'imp_a' end,
               case when p.isc_a is null then 'isc_a' end,
               case when i.single_string_max_a is null then 'single_string_max_a' end,
               case when i.max_isc_per_mppt_a is null then 'max_isc_per_mppt_a' end,
               case when p.imp_a <= 0 or p.isc_a < p.imp_a then 'invalid_panel_currents' end,
               case when i.single_string_max_a <= 0 or i.max_isc_per_mppt_a < i.single_string_max_a
                    then 'invalid_inverter_limits' end
           ], null) as review_reasons
    from {{ ref('panel_technical_comparison') }} p
    cross join {{ ref('inverter_technical_catalog') }} i
)
select pairs.*,
       case when cardinality(review_reasons) > 0 then 'review'
            when isc_a > max_isc_per_mppt_a then 'isc_above_limit'
            when imp_a > single_string_max_a then 'operating_current_above_limit'
            else 'within_stc_current_limits' end as stc_current_result
from pairs

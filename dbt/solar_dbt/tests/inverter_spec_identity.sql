-- A populated pilot must still match the exact current catalog identity.
with attached as (
    select g.product_id, g.title, g.source_url, g.producer_text,
           g.manufacturer_model, g.rated_ac_w, g.spec_url, g.manual_url
    from {{ ref('inverter_technical_catalog') }} g
    where g.manufacturer_model is not null
)
select attached.*
from attached
left join {{ ref('inverter_pilot_specs') }} s
  on s.product_id::text = attached.product_id
 and s.identity_sha256 = encode(sha256(convert_to(
     attached.title || chr(31) || attached.source_url || chr(31) || attached.producer_text,
     'UTF8')), 'hex')
where s.product_id is null
   or (attached.manufacturer_model, attached.rated_ac_w, attached.spec_url, attached.manual_url)
      is distinct from (s.manufacturer_model, s.rated_ac_w, s.spec_url, s.manual_url)

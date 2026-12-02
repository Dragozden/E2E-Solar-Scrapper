with silver as (select product_id from {{ ref('stg_inverter_offers') }}),
gold as (select product_id from {{ ref('inverter_technical_catalog') }})
(select * from silver except all select * from gold)
union all
(select * from gold except all select * from silver)

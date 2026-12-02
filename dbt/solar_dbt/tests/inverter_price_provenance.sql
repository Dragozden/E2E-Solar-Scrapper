with latest as (
    select raw.*, dense_rank() over (
        partition by raw.product_id order by runs.collected_at desc, raw.run_id desc
    ) as recency
    from {{ source('solar_bronze', 'inverter_scrape_raw') }} raw
    join {{ source('solar_bronze', 'inverter_scrape_runs') }} runs using(run_id)
), expected as (
    select product_id, run_id,
           case when count(distinct price_text) = 1 and count(distinct currency) = 1
                     and bool_and(currency = 'PLN') and count(currency) = count(*)
                     and not bool_or(conflict_fields ? 'price_text' or conflict_fields ? 'currency')
                     and min(price_text) ~ '^[0-9]{1,10}([.][0-9]{1,2})?$'
                then nullif(min(price_text)::numeric, 0) end as price_pln
    from latest where recency = 1 group by product_id, run_id
)
select g.product_id
from {{ ref('inverter_technical_catalog') }} g
full join expected e using(product_id)
where g.run_id is distinct from e.run_id or g.price_pln is distinct from e.price_pln

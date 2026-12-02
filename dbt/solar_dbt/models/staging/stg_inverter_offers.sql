-- One row per offer at its latest observed collection, including partial runs.
with observations as (
    select raw.*, runs.collected_at, runs.full_catalog,
           dense_rank() over (
               partition by raw.product_id
               order by runs.collected_at desc, runs.run_id desc
           ) as recency
    from {{ source('solar_bronze', 'inverter_scrape_raw') }} as raw
    join {{ source('solar_bronze', 'inverter_scrape_runs') }} as runs using (run_id)
)
select product_id, run_id, collected_at, full_catalog,
       array_agg(observed_category order by observed_category) as observed_categories,
       count(*) as observation_count,
       case when not bool_or(conflict_fields ? 'title') then min(title) end as title,
       case when not bool_or(conflict_fields ? 'source_url') then min(source_url) end as source_url,
       case when not bool_or(conflict_fields ? 'producer_text') then min(producer_text) end as producer_text,
       case when not bool_or(conflict_fields ? 'availability_hint') then min(availability_hint) end as availability_hint,
       bool_or(jsonb_array_length(conflict_fields) > 0) as has_conflict,
       case when not bool_or(conflict_fields ? 'price_text') then min(price_text) end as price_text,
       case when not bool_or(conflict_fields ? 'currency') then min(currency) end as currency,
       bool_or(conflict_fields ? 'price_text' or conflict_fields ? 'currency') as price_conflict
from observations
where recency = 1
group by product_id, run_id, collected_at, full_catalog

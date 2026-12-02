with expected as (
    select distinct on (raw.product_id) raw.product_id, raw.run_id,
           count(*) over (partition by raw.product_id, raw.run_id) as observation_count
    from {{ source('solar_bronze', 'inverter_scrape_raw') }} as raw
    join {{ source('solar_bronze', 'inverter_scrape_runs') }} as runs using (run_id)
    order by raw.product_id, runs.collected_at desc, raw.run_id desc
), actual as (
    select product_id, run_id, observation_count from {{ ref('stg_inverter_offers') }}
)
(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)

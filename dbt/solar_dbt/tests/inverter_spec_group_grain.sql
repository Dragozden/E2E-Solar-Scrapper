with grouped as (
    select product_id, count(*) as groups, count(distinct parameter_group) as unique_groups
    from {{ ref('inverter_spec_parameter_groups') }}
    group by product_id
)
select g.product_id
from {{ ref('inverter_technical_catalog') }} g
left join grouped x using(product_id)
where x.groups is distinct from 5::bigint or x.unique_groups is distinct from 5::bigint

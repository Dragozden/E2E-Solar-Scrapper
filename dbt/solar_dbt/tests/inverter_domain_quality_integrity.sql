with quality as (select * from {{ ref('inverter_domain_quality') }})
select product_id from quality group by product_id
having count(*) <> 7 or count(distinct domain) <> 7
union all
select product_id from quality
where fields_present < 0 or fields_present > field_count
   or fields_present + cardinality(missing_fields) <> field_count
   or (coverage_status = 'fields_present') <> (cardinality(missing_fields) = 0)
union all
select product_id from {{ ref('inverter_technical_catalog') }}
where product_id not in (select product_id from quality)

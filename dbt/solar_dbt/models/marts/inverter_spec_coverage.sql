with latest_import as (
    select distinct on (source_url) *
    from {{ ref('stg_inverter_specs') }}
    order by source_url, spec_id desc
)
select g.product_id, g.source_url, s.spec_id, s.imported_at, s.parser_version,
       coalesce((select count(*) from jsonb_object_keys(s.extracted_values)), 0) as extracted_field_count,
       jsonb_array_length(s.parse_issues) as issue_count,
       case when s.spec_id is null then 'no_snapshot'
            when s.page_title is distinct from g.title then 'identity_review'
            when jsonb_array_length(s.parse_issues) > 0 then 'incomplete'
            else 'fields_extracted' end as detail_status
from {{ ref('inverter_technical_catalog') }} g
left join latest_import s on s.source_url = g.source_url

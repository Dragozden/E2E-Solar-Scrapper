select spec_id, source_url, html_sha256, parser_version, imported_at,
       parsed->>'page_title' as page_title,
       parsed->'values' as extracted_values,
       parsed->'evidence' as field_evidence,
       parsed->'issues' as parse_issues
from {{ source('solar_bronze', 'inverter_spec_snapshots') }}

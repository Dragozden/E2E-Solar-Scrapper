select spec_id
from {{ source('solar_bronze', 'inverter_spec_snapshots') }}
where html_sha256 <> encode(sha256(html_bytes), 'hex')
   or source_url is distinct from parsed->>'source_url'
   or parser_version is distinct from parsed->>'parser_version'

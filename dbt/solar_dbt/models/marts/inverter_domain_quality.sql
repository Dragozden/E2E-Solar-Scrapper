-- Field coverage is separate from project qualification and regional/hardware approval.
with domains as (
    select g.product_id, d.domain, d.missing_fields, d.field_count
    from {{ ref('inverter_technical_catalog') }} g
    cross join lateral (values
        ('identity', array_remove(array[
            case when nullif(trim(g.producer_text), '') is null then 'manufacturer' end,
            case when g.manufacturer_model is null then 'manufacturer_model' end,
            case when g.has_conflict then 'catalog_conflict' end,
            'regional_hardware_revision'
        ], null), 4),
        ('ac_output', array_remove(array[
            case when g.rated_ac_w is null or g.rated_ac_w <= 0 then 'rated_ac_w' end,
            case when g.ac_phases is null or g.ac_phases not in (1,3) then 'ac_phases' end
        ], null), 2),
        ('dc_input', array_remove(array[
            case when g.max_pv_voltage_v is null or g.max_pv_voltage_v <= 0 then 'max_pv_voltage_v' end,
            case when g.max_pv_input_w is null or g.max_pv_input_w <= 0 then 'max_pv_input_w' end
        ], null), 2),
        ('mppt', array_remove(array[
            case when g.mppt_count is null or g.mppt_count <= 0 then 'mppt_count' end,
            case when g.strings_per_mppt is null or g.strings_per_mppt <= 0 then 'strings_per_mppt' end,
            case when g.full_load_min_v is null or g.full_load_max_v is null
                      or g.full_load_min_v <= 0 or g.full_load_max_v <= g.full_load_min_v then 'full_load_voltage_range' end,
            case when g.single_string_max_a is null or g.single_string_max_a <= 0 then 'single_string_max_a' end,
            case when g.max_isc_per_mppt_a is null or g.max_isc_per_mppt_a <= 0 then 'max_isc_per_mppt_a' end
        ], null), 5),
        ('battery', array_remove(array[
            case when g.battery_supported is null then 'battery_support' end,
            case when g.battery_supported is null or (g.battery_supported is true and
                 (g.battery_min_v is null or g.battery_max_v is null or g.battery_min_v <= 0 or g.battery_max_v <= g.battery_min_v)) then 'battery_voltage_range' end,
            case when g.battery_supported is null or (g.battery_supported is true and
                 (g.battery_max_a is null or g.battery_max_a <= 0)) then 'battery_max_a' end,
            case when g.battery_supported is null or (g.battery_supported is true and
                 nullif(trim(g.battery_models), '') is null) then 'battery_models' end,
            case when nullif(trim(g.battery_spec_url), '') is null then 'battery_spec_url' end
        ], null), 5),
        ('commercial', array_remove(array[
            case when g.price_pln is null then 'price_pln' end,
            case when g.availability_hint not in ('AVAILABLE','UNAVAILABLE') or g.availability_hint is null then 'confirmed_availability' end,
            'equipment_condition'
        ], null), 3),
        ('provenance', array_remove(array[
            case when g.spec_url is null then 'spec_url' end,
            case when g.manual_url is null then 'manual_url' end
        ], null), 2)
    ) d(domain, missing_fields, field_count)
)
select product_id, domain, missing_fields, field_count,
       field_count - cardinality(missing_fields) as fields_present,
       case when cardinality(missing_fields) = 0 then 'fields_present'
            when cardinality(missing_fields) = field_count then 'unreviewed'
            else 'partial_fields' end as coverage_status
from domains

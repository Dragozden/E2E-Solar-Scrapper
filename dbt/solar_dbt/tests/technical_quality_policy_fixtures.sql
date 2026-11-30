-- Deterministic SQL contract: no retailer, no real-data dependencies, no writes.
WITH base AS (
    SELECT '{"technical_source":"HTML","spec_id":1,"has_specification":true,
             "spec_power_matches_catalog":true,"model":"SYNTHETIC-ONLY",
             "technical_power_w":500,"efficiency_pct":22.5,"voc_v":45,"vmp_v":37,
             "isc_a":14.5,"imp_a":13.51,"parse_issues":[],
             "temp_coeff_voc_pct_c":-0.25,"temp_coeff_pmax_pct_c":-0.30,
             "temp_coeff_isc_pct_c":0.04,"nmot_c":45,
             "max_system_voltage_v":1500,"max_series_fuse_a":25,
             "area_m2":2.22,"mass_kg":23,"bifaciality_pct":80,
             "product_warranty_years":15,"performance_warranty_years":30}'::jsonb AS data,
           jsonb_build_object('technical_source','PDF_APPROVED','pdf_approval_id',1,
             'pdf_stc_quality','PASS','pdf_sha256',repeat('a',64),'pdf_review_sha256',repeat('b',64),
             'pdf_page',2,'pdf_variant_column',3,'pdf_approval_method','local_pdf_manual_v1',
             'pdf_source_url','https://sklepsoltech.pl/pl/p/file/synthetic/fixture.pdf') AS pdf
), cases(id, delta, use_pdf, e_stc, e_temp, e_limits, e_mech, e_add, e_resolved, e_screen) AS (
    VALUES
    ('all_good','{}'::jsonb,false,'PASS','PASS','PASS','PASS','PASS',0,true),
    ('warranty_conflict','{"parse_issues":["conflicting_product_warranty_years"]}',false,'PASS','PASS','PASS','PASS','REVIEW',0,true),
    ('missing_efficiency','{"efficiency_pct":null}',false,'INCOMPLETE','PASS','PASS','PASS','PASS',0,false),
    ('missing_temp','{"temp_coeff_voc_pct_c":null}',false,'PASS','INCOMPLETE','PASS','PASS','PASS',0,false),
    ('missing_fuse','{"max_series_fuse_a":null}',false,'PASS','PASS','INCOMPLETE','PASS','PASS',0,false),
    ('voltage_conflict','{"parse_issues":["conflicting_voc_v"]}',false,'REVIEW','PASS','PASS','PASS','PASS',0,false),
    ('unknown_issue','{"parse_issues":["future_parser_issue"]}',false,'REVIEW','REVIEW','REVIEW','REVIEW','REVIEW',0,false),
    ('invalid_json','{"parse_issues":{}}',false,'REVIEW','REVIEW','REVIEW','REVIEW','REVIEW',0,false),
    ('invalid_array_item','{"parse_issues":[null]}',false,'REVIEW','REVIEW','REVIEW','REVIEW','REVIEW',0,false),
    ('missing_html_issues','{"parse_issues":null}',false,'REVIEW','REVIEW','REVIEW','REVIEW','REVIEW',0,false),
    ('power_mismatch','{"spec_power_matches_catalog":false}',false,'POWER_MISMATCH','PASS','PASS','PASS','PASS',0,false),
    ('bad_power_consistency','{"imp_a":12}',false,'REVIEW','PASS','PASS','PASS','PASS',0,false),
    ('bad_coeff','{"temp_coeff_voc_pct_c":-25}',false,'PASS','REVIEW','PASS','PASS','PASS',0,false),
    ('fuse_below_isc','{"max_series_fuse_a":10}',false,'PASS','PASS','REVIEW','PASS','PASS',0,false),
    ('derived_area_mismatch','{"area_m2":3}',false,'REVIEW','PASS','PASS','REVIEW','PASS',0,false),
    ('cross_domain','{"parse_issues":["efficiency_vs_area_power_mismatch"]}',true,'REVIEW','PASS','PASS','REVIEW','PASS',0,false),
    ('pdf_resolves_stc','{"parse_issues":["conflicting_voc_v","range_not_exact_efficiency_pct","conflicting_voc_v","conflicting_bifaciality_pct"]}',true,'PASS','PASS','PASS','PASS','REVIEW',2,true),
    ('pdf_bad_hash','{"pdf_sha256":"invalid","parse_issues":["conflicting_voc_v"]}',true,'REVIEW','PASS','PASS','PASS','PASS',0,false),
    ('pdf_review','{"pdf_stc_quality":"REVIEW"}',true,'REVIEW','PASS','PASS','PASS','PASS',0,false),
    ('ocr_no_evidence','{"pdf_approval_method":"local_pdf_ocr_manual_v1"}',true,'REVIEW','PASS','PASS','PASS','PASS',0,false),
    ('ocr_valid','{"pdf_approval_method":"local_pdf_ocr_manual_v1","pdf_ocr_evidence_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","parse_issues":["conflicting_imp_a","combined_warranty_needs_review"]}',true,'PASS','PASS','PASS','PASS','REVIEW',1,true),
    ('pdf_wrong_power','{"spec_power_matches_catalog":false,"parse_issues":["conflicting_imp_a"]}',true,'POWER_MISMATCH','PASS','PASS','PASS','PASS',0,false),
    ('pdf_bad_stc','{"imp_a":12,"parse_issues":["conflicting_imp_a"]}',true,'REVIEW','PASS','PASS','PASS','PASS',0,false),
    ('no_spec','{"has_specification":false,"spec_id":null,"technical_source":"NONE","parse_issues":null}',false,'NOT_ENRICHED','NOT_ENRICHED','NOT_ENRICHED','NOT_ENRICHED','NOT_ENRICHED',0,false),
    ('pdf_without_html','{"spec_id":null,"parse_issues":null,"temp_coeff_voc_pct_c":null,"temp_coeff_pmax_pct_c":null,"temp_coeff_isc_pct_c":null,"max_series_fuse_a":null,"max_system_voltage_v":null,"area_m2":null,"mass_kg":null,"bifaciality_pct":null,"product_warranty_years":null,"performance_warranty_years":null}',true,'PASS','INCOMPLETE','INCOMPLETE','INCOMPLETE','INCOMPLETE',0,false),
    ('missing_model','{"model":null}',false,'PASS','PASS','PASS','PASS','PASS',0,false),
    ('ambiguous_temp','{"parse_issues":["grouped_temperature_coefficients_needs_review"]}',true,'PASS','REVIEW','PASS','PASS','PASS',0,false),
    ('ambiguous_fuse_v13','{"parse_issues":["ambiguous_max_series_fuse_a"],"max_series_fuse_a":null}',false,'PASS','PASS','REVIEW','PASS','PASS',0,false),
    ('ambiguous_voc_coefficient_v13','{"parse_issues":["ambiguous_temp_coeff_voc_pct_c"],"temp_coeff_voc_pct_c":null}',true,'PASS','REVIEW','PASS','PASS','PASS',0,false),
    ('ambiguous_area','{"parse_issues":["range_not_exact_mass_kg"]}',false,'PASS','PASS','PASS','REVIEW','PASS',0,true),
    ('pdf_unknown_not_resolved','{"parse_issues":["conflicting_future_field"]}',true,'REVIEW','REVIEW','REVIEW','REVIEW','REVIEW',0,false),
    ('mono_unspecified','{"bifaciality_pct":null}',false,'PASS','PASS','PASS','PASS','INCOMPLETE',0,true)
), fixture AS (
    SELECT c.id, c.e_stc, c.e_temp, c.e_limits, c.e_mech, c.e_add, c.e_resolved, c.e_screen, r.*
    FROM cases c CROSS JOIN base b
    CROSS JOIN LATERAL jsonb_to_record(b.data || CASE WHEN c.use_pdf THEN b.pdf ELSE '{}'::jsonb END || c.delta) AS r(
        technical_source text, spec_id bigint, has_specification boolean,
        spec_power_matches_catalog boolean, model text, technical_power_w numeric,
        efficiency_pct numeric, voc_v numeric, vmp_v numeric, isc_a numeric, imp_a numeric,
        parse_issues jsonb, temp_coeff_voc_pct_c numeric, temp_coeff_pmax_pct_c numeric,
        temp_coeff_isc_pct_c numeric, nmot_c numeric, max_system_voltage_v numeric,
        max_series_fuse_a numeric, area_m2 numeric, mass_kg numeric, bifaciality_pct numeric,
        product_warranty_years numeric, performance_warranty_years numeric,
        pdf_approval_id bigint, pdf_stc_quality text, pdf_sha256 text, pdf_review_sha256 text,
        pdf_source_url text, pdf_page integer, pdf_variant_column integer,
        pdf_approval_method text, pdf_ocr_evidence_sha256 text
    )
), actual AS (
    {{ solar_panel_quality('fixture') }}
)
SELECT id, e_stc, stc_quality_status, e_temp, temperature_quality_status,
       e_limits, electrical_limits_quality_status, e_mech, mechanical_quality_status,
       e_add, additional_quality_status, e_resolved, resolved_stc_issues,
       e_screen, has_string_screening_inputs
FROM actual
WHERE stc_quality_status IS DISTINCT FROM e_stc
   OR temperature_quality_status IS DISTINCT FROM e_temp
   OR electrical_limits_quality_status IS DISTINCT FROM e_limits
   OR mechanical_quality_status IS DISTINCT FROM e_mech
   OR additional_quality_status IS DISTINCT FROM e_add
   OR cardinality(resolved_stc_issues) IS DISTINCT FROM e_resolved
   OR has_string_screening_inputs IS DISTINCT FROM e_screen

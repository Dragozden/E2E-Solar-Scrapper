SELECT source_url
FROM {{ ref('panel_technical_quality') }}
WHERE stc_quality_status IS NULL
   OR stc_quality_status NOT IN ('PASS','REVIEW','INCOMPLETE','NOT_ENRICHED','POWER_MISMATCH')
   OR is_stc_comparable IS DISTINCT FROM (stc_quality_status = 'PASS')
   OR (is_stc_comparable AND (
         has_specification IS NOT TRUE OR spec_power_matches_catalog IS NOT TRUE
         OR stc_fields_present IS NOT TRUE OR stc_value_consistency_pass IS NOT TRUE
         OR stc_area_consistency_pass IS FALSE
         OR cardinality(stc_issues) <> 0 OR cardinality(cross_domain_issues) <> 0
         OR cardinality(unknown_quality_issues) <> 0
         OR (technical_source = 'PDF_APPROVED' AND approved_stc_provenance_pass IS NOT TRUE)))
   OR (cardinality(resolved_stc_issues) > 0 AND (
         approved_stc_provenance_pass IS NOT TRUE OR stc_value_consistency_pass IS NOT TRUE
         OR spec_power_matches_catalog IS NOT TRUE))
   OR has_string_screening_inputs IS DISTINCT FROM (
         stc_quality_status = 'PASS' AND temperature_quality_status = 'PASS'
         AND electrical_limits_quality_status = 'PASS' AND NULLIF(BTRIM(model), '') IS NOT NULL)
   OR temperature_quality_status IS NULL OR temperature_quality_status NOT IN ('PASS','REVIEW','INCOMPLETE','NOT_ENRICHED')
   OR electrical_limits_quality_status IS NULL OR electrical_limits_quality_status NOT IN ('PASS','REVIEW','INCOMPLETE','NOT_ENRICHED')
   OR mechanical_quality_status IS NULL OR mechanical_quality_status NOT IN ('PASS','REVIEW','INCOMPLETE','NOT_ENRICHED')
   OR additional_quality_status IS NULL OR additional_quality_status NOT IN ('PASS','REVIEW','INCOMPLETE','NOT_ENRICHED')

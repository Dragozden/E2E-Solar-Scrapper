{% macro solar_panel_quality(relation) %}
-- v1: independent, conservative qualification; never changes legacy status or evidence.
WITH inputs AS (
    SELECT q.*,
        (technical_power_w IS NOT NULL AND efficiency_pct IS NOT NULL
         AND voc_v IS NOT NULL AND vmp_v IS NOT NULL
         AND isc_a IS NOT NULL AND imp_a IS NOT NULL) AS stc_fields_present,
        (technical_power_w BETWEEN 100 AND 900
         AND efficiency_pct BETWEEN 10 AND 30
         AND voc_v BETWEEN 10 AND 100 AND vmp_v >= 10 AND voc_v > vmp_v
         AND isc_a BETWEEN 1 AND 40 AND imp_a >= 1 AND isc_a >= imp_a
         AND ABS(technical_power_w - vmp_v * imp_a) <= technical_power_w * 0.02
        ) IS TRUE AS stc_value_consistency_pass,
        CASE WHEN area_m2 > 0 AND technical_power_w IS NOT NULL AND efficiency_pct IS NOT NULL
             THEN ABS(technical_power_w / (10 * area_m2) - efficiency_pct) <= 2
             ELSE NULL END AS stc_area_consistency_pass,
        (technical_source = 'PDF_APPROVED' AND pdf_approval_id IS NOT NULL
         AND pdf_stc_quality = 'PASS'
         AND NULLIF(BTRIM(model), '') IS NOT NULL
         AND pdf_sha256 ~ '^[a-f0-9]{64}$'
         AND pdf_review_sha256 ~ '^[a-f0-9]{64}$'
         AND pdf_source_url ~ '^https://sklepsoltech[.]pl/pl/p/file/[^/?#]+/[^/?#]+[.]pdf$'
         AND pdf_page BETWEEN 1 AND 20 AND pdf_variant_column BETWEEN 0 AND 20
         AND ((pdf_approval_method = 'local_pdf_manual_v1' AND pdf_ocr_evidence_sha256 IS NULL)
           OR (pdf_approval_method = 'local_pdf_ocr_manual_v1'
               AND pdf_ocr_evidence_sha256 ~ '^[a-f0-9]{64}$'))
        ) IS TRUE AS approved_stc_provenance_pass,
        CASE WHEN jsonb_typeof(parse_issues) = 'array' THEN parse_issues
             WHEN spec_id IS NULL AND parse_issues IS NULL THEN '[]'::jsonb
             ELSE '["__INVALID_ISSUE_LIST__"]'::jsonb END AS quality_issue_input
    FROM {{ relation }} q
), grouped AS (
    SELECT i.*, a.*
    FROM inputs i
    CROSS JOIN LATERAL (
        SELECT
            COALESCE(array_agg(DISTINCT code ORDER BY code) FILTER (WHERE category = 'stc' AND NOT resolved), ARRAY[]::text[]) AS stc_issues,
            COALESCE(array_agg(DISTINCT code ORDER BY code) FILTER (WHERE resolved), ARRAY[]::text[]) AS resolved_stc_issues,
            COALESCE(array_agg(DISTINCT code ORDER BY code) FILTER (WHERE category = 'temperature'), ARRAY[]::text[]) AS temperature_issues,
            COALESCE(array_agg(DISTINCT code ORDER BY code) FILTER (WHERE category = 'limits'), ARRAY[]::text[]) AS electrical_limits_issues,
            COALESCE(array_agg(DISTINCT code ORDER BY code) FILTER (WHERE category IN ('mechanical', 'cross')), ARRAY[]::text[]) AS mechanical_issues,
            COALESCE(array_agg(DISTINCT code ORDER BY code) FILTER (WHERE category = 'cross'), ARRAY[]::text[]) AS cross_domain_issues,
            COALESCE(array_agg(DISTINCT code ORDER BY code) FILTER (WHERE category = 'additional'), ARRAY[]::text[]) AS additional_issues,
            COALESCE(array_agg(DISTINCT code ORDER BY code) FILTER (WHERE category = 'unknown'), ARRAY[]::text[]) AS unknown_quality_issues
        FROM (
            SELECT c.*,
                (category = 'stc' AND i.approved_stc_provenance_pass
                 AND i.stc_value_consistency_pass
                 AND i.spec_power_matches_catalog IS TRUE) AS resolved
            FROM (
                SELECT e.code,
                    CASE
                        WHEN code ~ '^(conflicting_|out_of_range_|range_not_exact_|upper_bound_not_exact_)(rated_power_w|efficiency_pct|voc_v|vmp_v|isc_a|imp_a)$'
                          OR code IN ('voc_not_above_vmp','isc_below_imp','pmax_vs_vmp_imp_mismatch') THEN 'stc'
                        WHEN code ~ '^(conflicting_|out_of_range_|range_not_exact_|upper_bound_not_exact_|ambiguous_)(temp_coeff_pmax_pct_c|temp_coeff_voc_pct_c|temp_coeff_isc_pct_c|nmot_c|noct_c)$'
                          OR code = 'grouped_temperature_coefficients_needs_review' THEN 'temperature'
                        WHEN code ~ '^(conflicting_|out_of_range_|range_not_exact_|upper_bound_not_exact_|ambiguous_)(max_system_voltage_v|max_series_fuse_a)$' THEN 'limits'
                        WHEN code ~ '^(conflicting_|out_of_range_|range_not_exact_|upper_bound_not_exact_)(area_m2|mass_kg|dimensions_mm|power_density_w_m2|cell_count)$' THEN 'mechanical'
                        WHEN code = 'efficiency_vs_area_power_mismatch' THEN 'cross'
                        WHEN code ~ '^(conflicting_|out_of_range_|range_not_exact_|upper_bound_not_exact_)(bifaciality_pct|product_warranty_years|performance_warranty_years)$'
                          OR code = 'combined_warranty_needs_review' THEN 'additional'
                        ELSE 'unknown'
                    END AS category
                FROM (
                    SELECT CASE WHEN jsonb_typeof(j.value) = 'string'
                                 THEN COALESCE(NULLIF(j.value #>> '{}', ''), '__INVALID_ISSUE__')
                                 ELSE '__INVALID_ISSUE__' END AS code
                    FROM jsonb_array_elements(i.quality_issue_input) AS j(value)
                ) e
            ) c
        ) classified
    ) a
), statuses AS (
    SELECT g.*,
        CASE
            WHEN has_specification IS NOT TRUE THEN 'NOT_ENRICHED'
            WHEN spec_power_matches_catalog IS FALSE THEN 'POWER_MISMATCH'
            WHEN cardinality(unknown_quality_issues) > 0 OR cardinality(stc_issues) > 0
              OR cardinality(cross_domain_issues) > 0 OR stc_area_consistency_pass IS FALSE THEN 'REVIEW'
            WHEN technical_source = 'PDF_APPROVED' AND NOT approved_stc_provenance_pass THEN 'REVIEW'
            WHEN (technical_source = 'HTML' AND spec_id IS NOT NULL
                  OR technical_source = 'PDF_APPROVED' AND approved_stc_provenance_pass) IS NOT TRUE THEN 'REVIEW'
            WHEN NOT stc_fields_present OR spec_power_matches_catalog IS NOT TRUE THEN 'INCOMPLETE'
            WHEN NOT stc_value_consistency_pass THEN 'REVIEW'
            ELSE 'PASS'
        END AS stc_quality_status,
        CASE
            WHEN has_specification IS NOT TRUE THEN 'NOT_ENRICHED'
            WHEN cardinality(unknown_quality_issues) > 0 OR cardinality(temperature_issues) > 0 THEN 'REVIEW'
            WHEN (temp_coeff_voc_pct_c IS NOT NULL AND NOT (temp_coeff_voc_pct_c >= -1 AND temp_coeff_voc_pct_c < 0))
              OR (temp_coeff_pmax_pct_c IS NOT NULL AND NOT (temp_coeff_pmax_pct_c >= -1 AND temp_coeff_pmax_pct_c < 0))
              OR (temp_coeff_isc_pct_c IS NOT NULL AND NOT (temp_coeff_isc_pct_c BETWEEN 0 AND 0.2))
              OR (nmot_c IS NOT NULL AND NOT (nmot_c BETWEEN 20 AND 80)) THEN 'REVIEW'
            WHEN temp_coeff_voc_pct_c IS NULL OR temp_coeff_pmax_pct_c IS NULL OR temp_coeff_isc_pct_c IS NULL THEN 'INCOMPLETE'
            ELSE 'PASS'
        END AS temperature_quality_status,
        CASE
            WHEN has_specification IS NOT TRUE THEN 'NOT_ENRICHED'
            WHEN cardinality(unknown_quality_issues) > 0 OR cardinality(electrical_limits_issues) > 0 THEN 'REVIEW'
            WHEN (max_system_voltage_v IS NOT NULL AND NOT (max_system_voltage_v BETWEEN 500 AND 2000))
              OR (max_series_fuse_a IS NOT NULL AND NOT (max_series_fuse_a BETWEEN 1 AND 60))
              OR (max_series_fuse_a IS NOT NULL AND isc_a IS NOT NULL AND max_series_fuse_a < isc_a) THEN 'REVIEW'
            WHEN max_system_voltage_v IS NULL OR max_series_fuse_a IS NULL THEN 'INCOMPLETE'
            ELSE 'PASS'
        END AS electrical_limits_quality_status,
        CASE
            WHEN has_specification IS NOT TRUE THEN 'NOT_ENRICHED'
            WHEN cardinality(unknown_quality_issues) > 0 OR cardinality(mechanical_issues) > 0 OR stc_area_consistency_pass IS FALSE THEN 'REVIEW'
            WHEN (area_m2 IS NOT NULL AND NOT (area_m2 > 0 AND area_m2 <= 9))
              OR (mass_kg IS NOT NULL AND NOT (mass_kg BETWEEN 5 AND 60)) THEN 'REVIEW'
            WHEN area_m2 IS NULL OR mass_kg IS NULL THEN 'INCOMPLETE'
            ELSE 'PASS'
        END AS mechanical_quality_status,
        CASE
            WHEN has_specification IS NOT TRUE THEN 'NOT_ENRICHED'
            WHEN cardinality(unknown_quality_issues) > 0 OR cardinality(additional_issues) > 0 THEN 'REVIEW'
            WHEN (bifaciality_pct IS NOT NULL AND NOT (bifaciality_pct BETWEEN 0 AND 100))
              OR (product_warranty_years IS NOT NULL AND NOT (product_warranty_years BETWEEN 1 AND 50))
              OR (performance_warranty_years IS NOT NULL AND NOT (performance_warranty_years BETWEEN 1 AND 50)) THEN 'REVIEW'
            WHEN bifaciality_pct IS NULL OR product_warranty_years IS NULL OR performance_warranty_years IS NULL THEN 'INCOMPLETE'
            ELSE 'PASS'
        END AS additional_quality_status
    FROM grouped g
)
SELECT statuses.*,
    'panel-quality-v1'::text AS quality_policy_version,
    (stc_quality_status = 'PASS') AS is_stc_comparable,
    (stc_quality_status = 'PASS' AND temperature_quality_status = 'PASS'
     AND electrical_limits_quality_status = 'PASS'
     AND NULLIF(BTRIM(model), '') IS NOT NULL) IS TRUE AS has_string_screening_inputs
FROM statuses
{% endmacro %}

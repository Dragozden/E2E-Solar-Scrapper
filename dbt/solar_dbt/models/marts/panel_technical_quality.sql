-- Preserve existing column order and legacy quality contract. Fill only missing fields.
WITH current_comparison AS (
    SELECT * FROM {{ ref('panel_technical_comparison') }}
), applicable AS (
    SELECT q.source_url, a.*
    FROM current_comparison q
    JOIN {{ source('solar_extended', 'panel_pdf_extended_approvals') }} a
      ON a.parent_spec_id = q.spec_id
    JOIN {{ source('solar_bronze', 'panel_spec_snapshots') }} s
      ON s.spec_id = a.parent_spec_id AND s.source_url = q.source_url
    WHERE q.spec_power_matches_catalog IS TRUE
      AND (
        (a.approval_method = 'local_pdf_extended_manual_v1'
          AND q.technical_source = 'PDF_APPROVED' AND q.pdf_stc_quality = 'PASS'
          AND a.stc_approval_id = q.pdf_approval_id AND a.pdf_sha256 = q.pdf_sha256
          AND a.pdf_page = q.pdf_page)
        OR
        (a.approval_method = 'local_pdf_extended_html_manual_v1'
          AND q.technical_source = 'HTML' AND q.pdf_approval_id IS NULL
          AND a.stc_approval_id IS NULL AND a.html_source_url = q.source_url
          AND a.html_model = q.model AND a.html_power_w = q.catalog_power_w
          AND q.datasheet_urls @> jsonb_build_array(a.html_pdf_url)
          AND a.evidence -> 'visual_confirmation' = 'true'::jsonb
          AND a.evidence -> 'report' ->> 'pdf_sha256' = a.pdf_sha256
          AND a.evidence -> 'report' -> 'pages_examined' = jsonb_build_array(a.pdf_page))
      )
      AND (a.max_series_fuse_a IS NULL OR a.max_series_fuse_a >= q.isc_a)
      AND (a.temp_coeff_voc_pct_c IS NULL OR q.temp_coeff_voc_pct_c IS NULL OR a.temp_coeff_voc_pct_c = q.temp_coeff_voc_pct_c)
      AND (a.temp_coeff_pmax_pct_c IS NULL OR q.temp_coeff_pmax_pct_c IS NULL OR a.temp_coeff_pmax_pct_c = q.temp_coeff_pmax_pct_c)
      AND (a.temp_coeff_isc_pct_c IS NULL OR q.temp_coeff_isc_pct_c IS NULL OR a.temp_coeff_isc_pct_c = q.temp_coeff_isc_pct_c)
      AND (a.max_system_voltage_v IS NULL OR q.max_system_voltage_v IS NULL OR a.max_system_voltage_v = q.max_system_voltage_v)
      AND (a.max_series_fuse_a IS NULL OR q.max_series_fuse_a IS NULL OR a.max_series_fuse_a = q.max_series_fuse_a)
), effective_inputs AS (
    SELECT
        q.overall_rank,
        q.scrape_id,
        q.scrape_run_id,
        q.title,
        q.source_url,
        q.price_pln,
        q.catalog_power_w,
        q.pln_per_watt,
        q.watt_per_pln,
        q.price_category,
        q.is_available,
        q.scraped_at,
        q.spec_id,
        q.spec_fetched_at,
        q.parser_version,
        q.spec_hash,
        q.spec_page_title,
        q.spec_quality,
        q.parse_issue_count,
        q.parse_issues,
        q.datasheet_urls,
        q.manufacturer,
        q.model,
        q.cell_technology,
        q.technical_power_w,
        q.efficiency_pct,
        q.voc_v,
        q.vmp_v,
        q.isc_a,
        q.imp_a,
        q.bifaciality_pct,
        q.cell_count,
        q.area_m2,
        q.power_density_w_m2,
        q.mass_kg,
        COALESCE(q.max_system_voltage_v, a.max_system_voltage_v)::NUMERIC(14,4) AS max_system_voltage_v,
        COALESCE(q.max_series_fuse_a, a.max_series_fuse_a)::NUMERIC(14,4) AS max_series_fuse_a,
        COALESCE(q.temp_coeff_pmax_pct_c, a.temp_coeff_pmax_pct_c)::NUMERIC(14,4) AS temp_coeff_pmax_pct_c,
        COALESCE(q.temp_coeff_voc_pct_c, a.temp_coeff_voc_pct_c)::NUMERIC(14,4) AS temp_coeff_voc_pct_c,
        COALESCE(q.temp_coeff_isc_pct_c, a.temp_coeff_isc_pct_c)::NUMERIC(14,4) AS temp_coeff_isc_pct_c,
        q.nmot_c,
        q.product_warranty_years,
        q.performance_warranty_years,
        q.has_specification,
        q.spec_power_matches_catalog,
        q.technical_status,
        q.is_technical_comparable,
        q.technical_source,
        q.html_spec_quality,
        q.html_parse_issue_count,
        q.pdf_approval_id,
        q.pdf_sha256,
        q.pdf_review_sha256,
        q.pdf_source_url,
        q.pdf_page,
        q.pdf_variant_column,
        q.pdf_approved_at,
        q.pdf_approval_method,
        q.pdf_ocr_evidence_sha256,
        q.pdf_stc_quality
    FROM current_comparison q LEFT JOIN applicable a USING (source_url)
), quality AS (
    {{ solar_panel_quality('effective_inputs') }}
)
SELECT quality.*, a.extended_approval_id, a.approved_at AS extended_approved_at,
       a.approval_method AS extended_approval_method,
       a.evidence AS extended_pdf_evidence
FROM quality LEFT JOIN applicable a USING (source_url)

SELECT q.source_url
FROM {{ ref('panel_technical_quality') }} q
JOIN {{ ref('panel_technical_comparison') }} c USING (source_url)
LEFT JOIN {{ source('solar_extended','panel_pdf_extended_approvals') }} a
  ON q.extended_approval_id = a.extended_approval_id
WHERE (q.extended_approval_id IS NOT NULL AND (
    a.parent_spec_id IS DISTINCT FROM q.spec_id
    OR q.stc_quality_status <> 'PASS'
    OR CASE a.approval_method
        WHEN 'local_pdf_extended_manual_v1' THEN (
            a.stc_approval_id IS DISTINCT FROM q.pdf_approval_id
            OR a.pdf_sha256 IS DISTINCT FROM q.pdf_sha256
            OR a.pdf_page IS DISTINCT FROM q.pdf_page
            OR q.approved_stc_provenance_pass IS NOT TRUE)
        WHEN 'local_pdf_extended_html_manual_v1' THEN (
            q.technical_source IS DISTINCT FROM 'HTML' OR q.pdf_approval_id IS NOT NULL
            OR a.stc_approval_id IS NOT NULL
            OR a.html_source_url IS DISTINCT FROM q.source_url
            OR a.html_model IS DISTINCT FROM q.model
            OR a.html_power_w IS DISTINCT FROM q.catalog_power_w
            OR (q.datasheet_urls @> jsonb_build_array(a.html_pdf_url)) IS NOT TRUE
            OR a.evidence -> 'visual_confirmation' IS DISTINCT FROM 'true'::jsonb
            OR a.evidence -> 'report' ->> 'pdf_sha256' IS DISTINCT FROM a.pdf_sha256
            OR a.evidence -> 'report' -> 'pages_examined' IS DISTINCT FROM jsonb_build_array(a.pdf_page))
        ELSE TRUE END))
   OR q.temp_coeff_voc_pct_c IS DISTINCT FROM COALESCE(c.temp_coeff_voc_pct_c, a.temp_coeff_voc_pct_c)
   OR q.temp_coeff_pmax_pct_c IS DISTINCT FROM COALESCE(c.temp_coeff_pmax_pct_c, a.temp_coeff_pmax_pct_c)
   OR q.temp_coeff_isc_pct_c IS DISTINCT FROM COALESCE(c.temp_coeff_isc_pct_c, a.temp_coeff_isc_pct_c)
   OR q.max_system_voltage_v IS DISTINCT FROM COALESCE(c.max_system_voltage_v, a.max_system_voltage_v)
   OR q.max_series_fuse_a IS DISTINCT FROM COALESCE(c.max_series_fuse_a, a.max_series_fuse_a)

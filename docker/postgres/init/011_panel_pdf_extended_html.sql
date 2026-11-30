-- Independent HTML-anchored approvals. Existing STC-linked rows remain intact.
ALTER TABLE bronze.panel_pdf_extended_approvals ADD COLUMN IF NOT EXISTS html_source_url TEXT;
ALTER TABLE bronze.panel_pdf_extended_approvals ADD COLUMN IF NOT EXISTS html_model TEXT;
ALTER TABLE bronze.panel_pdf_extended_approvals ADD COLUMN IF NOT EXISTS html_power_w INTEGER;
ALTER TABLE bronze.panel_pdf_extended_approvals ADD COLUMN IF NOT EXISTS html_pdf_url TEXT;
ALTER TABLE bronze.panel_pdf_extended_approvals ALTER COLUMN stc_approval_id DROP NOT NULL;
ALTER TABLE bronze.panel_pdf_extended_approvals DROP CONSTRAINT IF EXISTS panel_pdf_extended_approvals_approval_method_check;
ALTER TABLE bronze.panel_pdf_extended_approvals DROP CONSTRAINT IF EXISTS panel_pdf_extended_approval_anchor_check;
ALTER TABLE bronze.panel_pdf_extended_approvals ADD CONSTRAINT panel_pdf_extended_approval_anchor_check CHECK (
    (approval_method = 'local_pdf_extended_manual_v1' AND stc_approval_id IS NOT NULL
      AND num_nonnulls(html_source_url, html_model, html_power_w, html_pdf_url) = 0)
    OR
    (approval_method = 'local_pdf_extended_html_manual_v1' AND stc_approval_id IS NULL
      AND num_nonnulls(html_source_url, html_model, html_power_w, html_pdf_url) = 4
      AND length(btrim(html_model)) > 0 AND html_power_w BETWEEN 100 AND 900
      AND html_source_url ~ '^https://sklepsoltech[.]pl/pl/p/[^/?#]+/[0-9]+/?$'
      AND html_pdf_url ~ '^https://sklepsoltech[.]pl/pl/p/file/[^/?#]+/[^/?#]+[.]pdf$')
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_panel_pdf_extended_html_parent
    ON bronze.panel_pdf_extended_approvals (parent_spec_id) WHERE stc_approval_id IS NULL;

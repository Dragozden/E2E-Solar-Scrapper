# Stage 11.7a — independent technical quality domains

The new `gold.panel_technical_quality` view is a versioned, additive read model of `gold.panel_technical_comparison`. It preserves every legacy column, including `technical_status`, `is_technical_comparable`, raw `parse_issues` and PDF/OCR provenance. It does not modify Bronze, replace the existing Gold view, grant privileges, scrape, or approve evidence. Use `panel-quality-v1` for the new policy; do not interpret its PASS as a manufacturer certification.

## Policy

| Domain | Required fields | Additional gates |
|---|---|---|
| STC | rated power, efficiency, Voc, Vmp, Isc, Imp | catalog power agreement (existing <=1 W rule); known source; 100–900 W, efficiency 10–30%, Voc 10–100 V, Vmp >=10 V and Voc > Vmp, Isc 1–40 A, Imp >=1 A and Isc >= Imp; Pmax vs Vmp×Imp within 2%; applicable issue lists empty |
| Temperature | Pmax, Voc, Isc coefficients in %/°C | negative Pmax/Voc within [-1,0); Isc in [0,0.2]; optional NMOT 20–80 °C; no unresolved temperature/unknown warnings |
| Electrical limits | maximum system voltage, series fuse rating | 500–2000 V, 1–60 A; fuse rating cannot be below known Isc; no applicable warnings |
| Mechanical | area, mass | area >0 and <=9 m², mass 5–60 kg; no applicable warnings |
| Additional | bifaciality, both warranties | bifaciality 0–100%; warranty years 1–50; no applicable warnings; unspecified bifaciality remains INCOMPLETE, not zero |

These thresholds are deliberately conservative *project policy*, not electrical design standards. The 2% STC tolerance is tighter than the legacy HTML 12% consistency check and matches the PDF gate. If area is present, check efficiency vs Pmax/area at STC within 2 percentage points; an existing area/efficiency warning remains a cross-domain review even when a PDF exists. Unusual valid products may require review rather than automatic qualification.

`NOT_ENRICHED` means no snapshot or approval. STC `POWER_MISMATCH` takes precedence for known catalog mismatch; `REVIEW` denotes a conflict, malformed/unknown issue, invalid provenance or implausible present values; `INCOMPLETE` denotes missing required inputs when no earlier gate fails. The other domains report `PASS`, `REVIEW`, `INCOMPLETE` or `NOT_ENRICHED`; they do not imply overall suitability. Unknown issue codes fail closed in every domain. The lists preserve distinct issue codes; the original JSON is unchanged. The PDF may resolve recognized STC-only warnings if its own quality is PASS, approval method and hashes/page/source/model are present and acceptable, and merged STC values match power and pass the 2% check. Non-STC and cross-domain warnings never disappear. Provenance validation is structural, not re-verification of the physical document or the variant against a changed retailer URL. Optional fields remain from HTML; PDFs do not validate them. A null issue list is only accepted when no HTML snapshot exists.

`is_stc_comparable` is a candidate for STC comparison. `has_string_screening_inputs` means STC, temperature and electrical-limits groups PASS and a model label is present. It is an input-completeness indicator, **NOT** a compatibility verdict. Actual string design additionally requires independently confirmed manufacturer data, exact variant, inverter MPPT/start/max DC specifications, cold/hot cell-temperature conditions, Vmp temperature behavior, bifacial current uplift, protection/cabling and applicable design rules. Do not treat this view as an installation approval.

## Read-only diagnostics (pgAdmin as local database owner)

```sql
SELECT technical_status, stc_quality_status, COUNT(*) AS offers
FROM gold.panel_technical_quality
GROUP BY 1, 2 ORDER BY 1, 2;

SELECT d.domain, d.status, COUNT(*) AS offers
FROM gold.panel_technical_quality q
CROSS JOIN LATERAL (VALUES
  ('STC', q.stc_quality_status),
  ('Temperature', q.temperature_quality_status),
  ('Electrical limits', q.electrical_limits_quality_status),
  ('Mechanical', q.mechanical_quality_status),
  ('Additional', q.additional_quality_status)
) d(domain, status)
GROUP BY 1, 2 ORDER BY 1, 2;

SELECT COUNT(*) AS offers,
       COUNT(*) FILTER (WHERE is_technical_comparable) AS legacy_pass,
       COUNT(*) FILTER (WHERE is_stc_comparable) AS stc_pass,
       COUNT(*) FILTER (WHERE has_string_screening_inputs) AS screening_inputs,
       COUNT(*) FILTER (WHERE cardinality(unknown_quality_issues)>0) AS unknown_issue_rows
FROM gold.panel_technical_quality;

SELECT overall_rank, model, technical_source, technical_status, stc_quality_status,
       stc_issues, resolved_stc_issues, cross_domain_issues, unknown_quality_issues,
       additional_issues, stc_fields_present, stc_value_consistency_pass, stc_area_consistency_pass
FROM gold.panel_technical_quality
WHERE technical_status IS DISTINCT FROM stc_quality_status
   OR cardinality(unknown_quality_issues)>0
ORDER BY overall_rank;
```

Do not expose the new view through the dashboard until its observed coverage and tests are reviewed. Existing reader grants and the old dashboard remain unchanged. To expose the view later, use an explicit SELECT-only grant through the existing reader bootstrap; no broad grants. The fixture test contains 30 synthetic cases; the two other singular tests validate current-offer grain and gate invariants. Full `dbt build` also runs existing tests. There is no schema migration or external network request by this patch.

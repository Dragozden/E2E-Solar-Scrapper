# Step 11.7b.5b — batch diagnostics

Read-only local pipeline. No network, DB access, migration or approval. Export a fresh gap plan using the existing preview script; the plan is an input snapshot, not an authority for write operations. The manifest explicitly maps product URL and linked PDF URL to a filename in a local directory. Mapping alone is not proof of document origin or variant identity. Missing files, stale offers and unlinked documents have individual status codes. Max 25 jobs, 20 MiB per PDF, 20 pages per document, four optional normalized regions per document. A region requires a single page. Optional sha256 pins already known bytes.

Each PDF is read once as bounded bytes, then inspected with standard text extraction, alternate tight layout extraction and optional explicit crops. Layout aliases are limited to named labels; raw crop text and page region are retained. The methods are not independent measurements. Any conflicting candidate or unparsed recognized label triggers review; alternate extraction can be overly conservative. A candidate is NOT an approval. The existing approval CLI re-extracts, validates against the current database, and requires visual verification; batch reports are never passed into it. No model extraction, STC cross-check, fuse vs Isc comparison (the existing plan does not include Isc), automatic table discovery, or OCR is performed. OCR review suggested is a heuristic based on images and incomplete fields, not proof of rasterized values. Do not equate file name, URL or model family with exact variant. Jinko 470 DB/DV, Jinko 590 N suffix, JA 625 SFR, LONGi 480 BF and missing AIKO model require review. The JA 470 PL document retains the negative Isc conflict.

## Run (PowerShell, repository root)

```powershell
$downloads = "$env:USERPROFILE\Downloads"
$queue = "$downloads\SolarSpecs\queue"
uv run --frozen python scripts/preview_panel_pdf_extended.py --plan --queue-root $queue | Out-File -Encoding utf8 "$downloads\pdf_extended_plan_current.json"
uv run --frozen --with "pdfplumber==0.11.9" python scripts/preview_panel_pdf_batch.py --plan "$downloads\pdf_extended_plan_current.json" --manifest "$downloads\pdf_batch_manifest.json" --pdf-root $downloads | Out-File -Encoding utf8 "$downloads\pdf_batch_report.json"
```

The manifest covers eight previously linked candidates remaining after Risen and Trina approvals. Unlinked offers are not part of this manifest. Add only known linked PDFs. Do not rename a PDF to simulate provenance. Missing files are expected. Start with JA_470.pdf already present, and add LONGi_540.pdf, LONGi_620.pdf, LONGi_480.pdf from the corresponding manifest URLs. Fresh plan may exclude offers that are no longer gaps. Use exact linked URL from current plan.

States: ALL_MISSING_VALUES_FOUND_REVIEW = all missing fields have a diagnostic candidate and no recognized field is disputed, not a model or write approval; MANUAL_REVIEW = missing/conflicting/unparsed; MISSING_LOCAL_FILE; NOT_IN_CURRENT_GAPS; UNLINKED_DOCUMENT; ERROR. See per-method evidence for each field.

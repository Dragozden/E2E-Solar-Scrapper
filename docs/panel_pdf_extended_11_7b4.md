# Step 11.7b.4a — extended PDF preview

The existing STC approvals remain untouched. The new CLI identifies gaps among STC-qualified current offers and locates local queue documents by exact current product URL, known PDF URL and nominal power. A match to job metadata is not proof of manufacturer variant identity or document origin. No network access or SQL writes; `--plan` uses a read-only transaction. `--folder`/`--pdf` do not open a DB connection.

## Usage (Windows, repository root)

```powershell
$queue = "$env:USERPROFILE\Downloads\SolarSpecs\queue"
uv run --frozen python scripts/preview_panel_pdf_extended.py --plan --queue-root $queue
uv run --frozen --with "pdfplumber==0.11.9" python scripts/preview_panel_pdf_extended.py --folder "$queue\<folder-id>" --page 2
uv run --frozen --with "pdfplumber==0.11.9" python scripts/preview_panel_pdf_extended.py --pdf "$env:USERPROFILE\Downloads\Risen_620.pdf" --model "RSM132-11-620BN" --power 620 --page 2
```

Without `--page`, all pages (max 20) are examined. Local PDF limit is 20 MiB. JSON output is ASCII escaped for PowerShell 5.1. `--plan` without `--queue-root` lists known linked URLs without inspecting local files. `--folder` reads existing queue `job.json` and `document.pdf`; explicit `--pdf` has no verified URL provenance. Neither mode automatically downloads anything. `LOCAL_PDF_REVIEW` means only that a matching local file/job exists, not that the PDF hash or model identity has been validated.

Each field has `CANDIDATE_ONLY`, `REVIEW_REQUIRED` or `NO_EVIDENCE`, raw text lines, page and value when unambiguous within the selected text. Whole-line PDF text can combine columns, so every candidate still requires visual verification of the table, exact model/power/suffix, revision, source URL, and applicable variant. No model identifier is inferred; `model_verified=false` always. A reverse-current limit is not a series fuse rating. Alternative values and incomplete units are not accepted. Explicit %/K is equivalent to %/degree C for temperature increments. Textless PDFs need separately reviewed OCR; this step does not run OCR. No automatic approval, new migrations or Gold changes. The optional Isc guard in the pure function is not wired to the standalone CLI, so compare candidate fuse rating with the correct current before any future approval.

A future approval layer should store immutable field evidence (PDF SHA256, exact variant, page, source URL, raw text, review hash, reviewer confirmation), independently of STC approval; fill only currently missing verified fields and never silently replace conflicting HTML or STC data. Do not run any source requests before confirming access permission. No thresholds are relaxed to reach a coverage target.

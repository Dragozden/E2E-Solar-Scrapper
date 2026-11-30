# Step 11.7b.1 — audit stored HTML evidence

`preview_panel_raw_recovery.py` selects current Gold offers with STC PASS but missing string screening inputs, joining the exact `spec_id` to Bronze. It uses a PostgreSQL read-only transaction, no HTTP requests, no writes and no modifications to the existing HTML parser. Only missing fields are examined. Source URL, snapshot ID/hash, parser version and exact evidence are retained in the JSON report.

`DIRECT_CANDIDATE` means a recognized explicit label and single value within conservative policy bounds; it does not certify a manufacturer parameter. `REVIEW_REQUIRED` includes ambiguous or conflicting values, protection terminology, reverse current and model identity. `NO_EVIDENCE` means no supported evidence was recognized, not necessarily no evidence in the source. Existing populated fields are not audited by this tool. In particular, a max system voltage written as alternatives must not be reduced to the first number. Existing STC PDF approval does not certify HTML temperature/limit fields.

Run from repository root:

```powershell
uv run --frozen python -m pytest -q tests/test_panel_raw_recovery.py
uv run --frozen python scripts/preview_panel_raw_recovery.py
```

For an export:

```powershell
uv run --frozen python scripts/preview_panel_raw_recovery.py | Out-File -Encoding utf8 "$env:USERPROFILE\Downloads\panel_raw_recovery.json"
```

If the script fails, inspect stderr and the exit code. The file is a diagnostic only, not an import format. Compare the full database result with the previously exported excerpts; the latter omit some labels. On the supplied filtered excerpts, 11 direct candidates, 9 reviews, and 29 missing fields were identified; all missing fields had direct candidates for ranks 3, 5 and 13. Results may differ on the full snapshot. No automatic application is included. A later reviewed replay must preserve prior snapshot evidence, reject conflicting values, and verify that the current snapshot and model still match before appending a new version. Do not modify previous snapshots or alter approved STC values.

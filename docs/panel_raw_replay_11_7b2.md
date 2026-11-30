# Step 11.7b.2 — reviewed raw recovery replay

Prerequisites: Step 11.6.3a (shared PostgreSQL source lock), 11.7a and 11.7b.1. The existing preview now uses ASCII-escaped JSON to avoid Windows PowerShell 5.1 stdout encoding errors. No HTTP, schema migration, PDF approval or production parser change.

The new CLI is intentionally two-phase: `--plan PATH` creates a new JSON file without DB writes, then `--apply PATH` recomputes the entire plan from live Gold/Bronze and requires an exact match. A stale plan, concurrent source activity, unsupported field, or failed Gold validation prevents commit. Existing values, unknown issues, review candidates, model identity and prior PDF approvals are not changed. Only explicit DIRECT_CANDIDATE numeric fields are eligible. The CLI serializes writes with a transaction-scoped advisory lock shared with the scraper's session lock and short table locks on snapshots and approvals. Run with all Airflow/CLI scrapers and dbt jobs idle; avoid simultaneous administrative writes. No bypass or automatic retry is provided.

New versions preserve original fetched_at, raw attributes, original page title, datasheet links and parse issues. Gold's existing sort `(fetched_at DESC, spec_id DESC)` selects the newly appended row. The new hash includes the source URL, preserved timestamp, original data and recovery lineage; `normalized_values._raw_recovery` stores parent ID/hash/version, field-specific source label/value and rule. This is not a new HTTP observation or manufacturer's certification. Existing snapshots are never updated/deleted. On any failed Gold verification, the connection context rolls back all inserts. The old plan cannot be applied a second time; create a new plan, which should contain zero direct candidates under unchanged data.

Run from repository root in PowerShell after verifying the backup:

```powershell
$plan = "$env:USERPROFILE\Downloads\panel_raw_replay_plan.json"
uv run --frozen python scripts/replay_panel_raw_recovery.py --plan $plan
Get-Content -Raw $plan
# Review the exact fields and parent evidence before opting in:
uv run --frozen python scripts/replay_panel_raw_recovery.py --apply $plan
```

Use a new file name if the plan already exists. Do not force overwrite or edit the plan to change values. Expected based on the 25 November audit: eight new snapshots, eleven fields, three additional screening candidates (27 -> 30). This is conditional; no changes should be made if the plan differs until reviewed. Test against the real database before committing to Git.

Limitations: the original HTML parser still does not recognize these aliases on fresh observations; a changed future HTML snapshot can supersede the replay. Existing populated fields are not audited. No PDF or ambiguous labels are resolved. Replayed values retain retailer provenance, not manufacturer evidence. The SQL transaction is not tested here on a live database. The plan is stored locally outside the repo; it is not a trusted external import format.

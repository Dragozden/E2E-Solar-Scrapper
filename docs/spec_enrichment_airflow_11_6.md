# Airflow — bounded technical enrichment

The batch CLI owns candidate selection, cooldown, per-product commits and stop-on-error. Airflow orchestrates a plan, an optional bounded live run and read-only coverage validation. PDF and OCR approvals remain manual.

| Configuration | Plan | Product requests | Product writes |
| --- | --- | --- | --- |
| Manual plan (default) | yes | no | no |
| Manual preview | yes | up to limit | no |
| Manual write | yes | up to limit | yes |
| Scheduled, explicitly enabled | yes | up to 5 | yes |

Manual preview/write still require explicit source-access and no-parallel-scrape confirmations. The four cooperating CLI entrypoints use a shared PostgreSQL advisory lock (Step 11.6.3a). The lock is session-scoped; all must connect to the same database. It is not a guarantee against loss of the DB session during HTTP I/O or against uncoordinated external clients. Airflow additionally shares a one-slot pool between catalog and enrichment tasks. On a new installation, after Airflow is ready and no jobs are running, execute `scripts/setup_airflow_pool.ps1` on Windows, or `docker compose exec airflow airflow pools set solar_source_access 1 "Shared solar scraping pool"` from `docker/`. The existing Airflow state volume preserves the pool. No automatic pool creation at container startup is implemented.

## Scheduled mode (off by default)

The exact environment value `SOLAR_SPEC_AUTO_ENABLED=true` in the root `.env` enables the daily cron `0 3 * * *` in Europe/Warsaw. Absent or any other value disables the schedule. Scheduled tasks check this opt-in again at execution, fall back to PLAN if disabled, and use a fixed write policy when enabled. Manual runs retain their normal explicit configuration. Unsupported run types fail closed. Set the opt-in only after confirming that the source permits unattended scraping at the configured rate, and after validating the shared source lock and current DAGs. This setting is an operator attestation, not a website permission check. The CLI keeps the default 30-day cooldown; no rechecking saved partials is enabled. No eligible products means no product requests.

Pause the enrichment DAG before changing the opt-in, ensure no active runs, recreate only Airflow to reload the environment, check imports, verify the schedule in the UI, then unpause only if access is authorized. Airflow can schedule a first run shortly after unpause depending on its timetable and prior runs. Inspect the first actual scheduled run and the next scheduled date. To disable, pause the DAG, wait for running jobs to finish, remove the opt-in or set it to `false`, recreate only Airflow, and verify the schedule is absent. No database volumes should be removed.

All enrichment tasks have zero retries, no catchup, and at most one active DAG run. A failed subprocess fails the task and prevents downstream validation; earlier per-product commits remain. Inspect errors and pause the DAG before the next scheduled run if a source rejects access (including HTTP 403/429). There is no persistent automatic circuit breaker across daily runs. The final checks do not substitute for full dbt build. No automatic freshness dependency on the catalog DAG is introduced; stale catalog data must be investigated. Never blindly retry failed network operations.

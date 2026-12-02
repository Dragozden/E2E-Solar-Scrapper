# 12.1b — catalog collection preview (no database writes)

## Observed page contract

The operator's saved first on-grid page contained 26 product tiles in the DOM;
24 belonged to the nearest container of `Lista produktów`. The remaining two
were unrelated recommendation tiles. The 24 product IDs agreed with their URL
suffixes; all had PLN price attributes and `buy-button is-buyable="1"`. Nine
were titled hybrid despite their on-grid category membership. These are raw
catalog hints, not verified technical classifications or stock confirmations.

`inspect_catalog_page` retains the explicit producer, currency, product ID,
observed category, title type hint, price text, availability hint, and flags.
A title type hint is not authoritative. Cross-category reconciliation keys by
retailer product ID and preserves each observation; disagreements are exposed
rather than silently choosing a value. Repeated IDs within the same category
abort collection. The canonical URL and next-page links must match the expected
category and page. Two equivalent next controls are allowed.

## CLI

Offline (no network or database connection):

```powershell
uv run --frozen python scripts/collect_inverter_catalog.py --html "$env:USERPROFILE\Downloads\inverters_on_grid.html" --category on_grid
```

Optional single-category smoke test, only where automated access is authorized
and consistent with the site's terms:

```powershell
uv run --frozen python scripts/collect_inverter_catalog.py --live --confirm-source-permission --category on_grid --max-pages 2 --delay 10
```

The `--category all` option covers on_grid, hybrid and off_grid. Page limit
is **per category**, default 2, maximum 50. The output's `complete` field is
false if a page cap stops traversal before the last page. Do not treat partial
reports as a full catalogue. An HTTP or parser failure returns nonzero and
produces no JSON report. Save output only if exit status is zero. A successful
report still requires review before any future Bronze import.

The live command shares the PostgreSQL advisory lock used by existing source
entrypoints, probes the session before and after each request, reads robots.txt
first, enforces a delay of at least ten seconds (or stricter recognized robot
limits), refuses redirects, caps response size, and does not retry. The bounded catalog policy parser supports wildcard and terminal anchor
rules, with exact agent groups and longest matching rules. Malformed rules
and ambiguous cases fail closed. Request-rate supports N/S and N/Ss (seconds),
including the observed Soltech 1/1s; other units fail closed. The enforced
interval is at least S/N seconds and the maximum of recognized applicable
limits. Content-Signal is not an authorization mechanism for this collector;
verify permitted use and site terms independently. It is not a general RFC
9309 implementation.
Manual permission/terms verification remains necessary. An offline policy
check is available using `--robots-file PATH --category on_grid --max-pages 2`.
A live run always rereads robots.txt; an offline file never authorizes HTTP. The lock cannot prevent
an in-flight HTTP request from completing if its DB session dies mid-request.

HTTP preview deliberately uses direct HTML rather than browser subresources;
if static HTML lacks the required scope or markup, it fails rather than falling
back to a broad extraction. Live HTTP has not been validated against Soltech;
the actual first saved page and synthetic HTTP sequences were tested offline.
Canonical pagination links on later pages may differ; inspect before loosening
validation. No credentials or full HTML are written into the JSON.

## Next

After validating the multi-page preview, implement a separate append-only
Bronze run/observation schema and transactional loader. Keep catalog category
membership many-to-many; keep technical snapshots and MPPT limits independent.
No Airflow integration, schedule, migration, price conversion or technical
approval in this step. No changes to the panel extraction workflow.

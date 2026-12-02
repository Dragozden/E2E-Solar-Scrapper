# Step 12.1a — offline inverter source reconnaissance

Source: Soltech only. Start with the dedicated string inverter categories:
- https://sklepsoltech.pl/inwertery-sieciowe
- https://sklepsoltech.pl/inwertery-hybrydowe
- https://sklepsoltech.pl/inwertery-wysypowe

The broader inverter catalog also includes accessories. Do not equate category membership or title with verified electrical specifications. No automated network access, database writes, or changes to the production panel extractor in this step.

Save a rendered product-list fragment as UTF-8 HTML (from the browser developer tools, copy outerHTML of the nearest ancestor of the heading `Lista produktów` that contains the product tiles). Alternatively use browser Save Page As (HTML only); it may omit dynamically generated tiles. Run `python scripts/preview_inverter_catalog.py --html FILE --category on_grid` (or hybrid/off_grid). The tool reports the attributes already used by the panel scraper, but does not parse a power rating from a product name. A missing notifier is NOT proof of availability. The URL must be a product URL on the exact HTTPS host. Ambiguous URLs, missing attributes and duplicates remain visible in the report. The output is a diagnostic, not an import file.

## Planned data model (not a migration)
- Raw offers: source URL, title, price text, category, availability evidence, observed timestamp, run ID.
- Technical snapshots: model/version, AC rated power, phase count, DC max voltage, startup voltage, max PV generator power, max PV input power (separate), MPPT count and per-tracker records, raw data, PDF evidence and quality status.
- MPPT records: index, allowed physical string inputs, operating voltage bounds, full-power voltage bounds if stated, max operating current, max short-circuit current. Preserve unequal limits. Do not assign aggregate limits to every tracker.
- Compatibility consumes only reviewed data. A result is screening, not an installation approval. Missing information must remain unknown, not zero.

Pilot scope: 1–3 local category snapshots. No new dependencies. The parser is tested on synthetic DOM fragments based on the existing panel extractor. Live inverter DOM not yet verified. No changes to GitHub or production database.

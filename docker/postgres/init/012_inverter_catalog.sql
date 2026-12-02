CREATE TABLE IF NOT EXISTS bronze.inverter_scrape_runs (
    run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_sha256 text NOT NULL UNIQUE CHECK (report_sha256 ~ '^[0-9a-f]{64}$'),
    collected_at timestamptz NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now(),
    policy text NOT NULL CHECK (policy = 'inverter-catalog-collection-v1'),
    mode text NOT NULL CHECK (mode IN ('LIVE_PREVIEW', 'OFFLINE_PREVIEW')),
    requested_categories jsonb NOT NULL CHECK (jsonb_typeof(requested_categories) = 'array'),
    category_complete jsonb NOT NULL CHECK (jsonb_typeof(category_complete) = 'object'),
    complete boolean NOT NULL,
    full_catalog boolean NOT NULL CHECK (NOT full_catalog OR complete),
    page_count integer NOT NULL CHECK (page_count BETWEEN 1 AND 150),
    observation_count integer NOT NULL CHECK (observation_count > 0),
    unique_offers integer NOT NULL CHECK (unique_offers BETWEEN 1 AND observation_count),
    http_requests integer NOT NULL CHECK (http_requests >= 0)
);
CREATE TABLE IF NOT EXISTS bronze.inverter_scrape_raw (
    observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint NOT NULL REFERENCES bronze.inverter_scrape_runs(run_id),
    product_id text NOT NULL CHECK (product_id ~ '^[1-9][0-9]{0,11}$'),
    source_url text NOT NULL,
    catalog_page text NOT NULL,
    page_number integer NOT NULL CHECK (page_number BETWEEN 1 AND 50),
    html_sha256 text NOT NULL CHECK (html_sha256 ~ '^[0-9a-f]{64}$'),
    observed_category text NOT NULL CHECK (observed_category IN ('on_grid','hybrid','off_grid')),
    title text NOT NULL CHECK (length(title) > 0),
    producer_text text,
    currency text,
    price_text text NOT NULL,
    title_type_hint text CHECK (title_type_hint IN ('on_grid','hybrid','off_grid')),
    availability_hint text NOT NULL CHECK (availability_hint IN ('UNKNOWN','BUYABLE_HINT','NOT_BUYABLE_HINT','NOTIFIER_PRESENT')),
    flags jsonb NOT NULL CHECK (jsonb_typeof(flags) = 'array'),
    conflict_fields jsonb NOT NULL CHECK (jsonb_typeof(conflict_fields) = 'array'),
    raw_observation jsonb NOT NULL CHECK (jsonb_typeof(raw_observation) = 'object'),
    UNIQUE (run_id, observed_category, product_id)
);
CREATE INDEX IF NOT EXISTS inverter_raw_product_run_idx ON bronze.inverter_scrape_raw(product_id, run_id);

CREATE TABLE IF NOT EXISTS bronze.inverter_subset_lineage (
    run_id bigint PRIMARY KEY REFERENCES bronze.inverter_scrape_runs(run_id),
    provenance jsonb NOT NULL CHECK (jsonb_typeof(provenance) = 'object')
);

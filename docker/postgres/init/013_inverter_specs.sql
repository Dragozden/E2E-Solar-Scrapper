CREATE TABLE IF NOT EXISTS bronze.inverter_spec_snapshots (
    spec_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_url text NOT NULL,
    html_sha256 text NOT NULL CHECK (html_sha256 ~ '^[0-9a-f]{64}$'),
    parser_version text NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now(),
    html_bytes bytea NOT NULL,
    parsed jsonb NOT NULL CHECK (jsonb_typeof(parsed) = 'object'),
    UNIQUE(source_url, html_sha256, parser_version)
);

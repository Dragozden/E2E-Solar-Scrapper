# Run after the Airflow service is ready, with no active solar scrapes.
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..\docker')
try {
    docker compose exec -T airflow airflow pools set solar_source_access 1 'Shared solar scraping pool'
    if ($LASTEXITCODE -ne 0) { throw 'Airflow pool setup failed' }
    docker compose exec -T airflow airflow pools list
    if ($LASTEXITCODE -ne 0) { throw 'Airflow pool verification failed' }
} finally {
    Pop-Location
}

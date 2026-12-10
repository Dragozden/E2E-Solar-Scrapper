# Local operation and future home server

The current workstation runs the application. A home server is the intended destination once the hardware is available. Host address, operating system, storage layout and remote access remain to be selected.

## Current services

Run Compose from docker/. Published ports bind to 127.0.0.1. The dashboard is at http://127.0.0.1:8501. Its pages include panel analytics, inverter offers, a PV pair designer and a cash-flow calculator.

The inverter technical catalog has eighteen pilot variants. Complete string qualification still requires variant-specific hot Vmp evidence and all applicable manufacturer limits. Annual simulations use explicit weather and equipment assumptions.

## Prepare a migration

1. Preserve the Git revision, uv.lock and Docker build files. Rebuild images for the new host architecture.
2. Create a fresh PostgreSQL backup and run scripts/postgres_backup.py verify BACKUP --include-inverter-specs. Store the archive, checksum manifest and restore report on protected storage.
3. Transfer root .env, docker/.env and dashboard/.env over a protected channel. Keep secret values outside Git.
4. Inventory Docker volumes with docker compose config --volumes. PostgreSQL data, Airflow state/logs and pgAdmin configuration have separate lifecycles. The PostgreSQL dump covers database content. Airflow SQLite, logs and other service state require a separate transfer while their writers are stopped.
5. On the new host, restore into a separate fresh PostgreSQL destination and compare Bronze counts, inverter lineage, Gold catalogs and historical observations against the verified report.
6. Build dbt models, then run scripts/grant_pv_designer_reader.py and its --check mode. Start the dashboard and verify all pages and report imports.
7. Keep the workstation copy available during acceptance. Enable scheduled collection on only one host after the destination has passed acceptance.

Retain localhost bindings initially. LAN/VPN exposure and authentication can be configured once the destination and intended users are known. Check backup destinations and capacity on the selected machine.

## Reproduce an annual simulation

From the repository root, provide an existing complete PVGIS hourly JSON file and a new output path.

    uv run --frozen python scripts/simulate_pv_year.py --weather WEATHER.json --output RESULT.json --array-kw 13 --inverter-kw 10 --gamma-pct-c=-0.26 --module-efficiency 0.241

The output records weather and model hashes, monthly totals and scenario assumptions. Upload it on the economics page. The yield estimate and electrical string qualification are separate steps of the project workflow.

## Transfer a saved PV configuration

On the designer page, download the project JSON and retain it with your project files. After migration, upload it and select Apply configuration. The application restores equipment selection, module count, cold-cell temperature and extra costs, then recalculates prices and checks from the destination catalog. Stored results do not override current catalog data. Missing catalog equipment is reported before changing the form. This file complements the database backup; it does not contain weather or annual simulation reports.

## Simulate the saved equipment selection

Use `uv run --frozen python scripts/simulate_pv_year.py --project PROJECT.json --weather WEATHER.json --output RESULT.json`. Project mode reads qualified module power, Pmax temperature coefficient, module efficiency and inverter AC rating from the current Gold catalog. It rejects missing equipment, changed titles and manual equipment overrides. Inverter conversion efficiency and loss/thermal assumptions remain explicit scenario defaults or CLI inputs. The report records equipment identifiers, module count and the project file SHA-256. The economics page compares equipment identifiers and module count when a designer configuration is present; older unlinked reports require a manual consistency check. Annual energy simulation does not establish electrical string qualification.

## Technical coverage domains

`gold.inverter_domain_quality` records seven domains per offer: identity, AC output, DC input, MPPT, battery, commercial data and provenance. `fields_present` means the listed checks have populated usable fields; it does not mean installation approval. Missing regional/hardware revision, equipment condition and missing battery parameters remain explicit. The pilot has AC phase and per-tracker string counts for the eight reviewed FoxESS models; per-string current is still unknown for the four larger two-input models. Source tables and interpreted values are recorded in the FoxESS evidence files in docs/.

Battery interface data for the five Huawei MAP0 variants is sourced from the Polish manufacturer specification page and recorded in `docs/huawei_map0_battery_evidence.json`. The catalog stores supported battery model names, voltage range and current limit separately from PV input parameters. Other offers remain unknown; a missing battery field does not mean battery support is absent. Battery selection, firmware/configuration matching and storage energy simulation remain separate work.

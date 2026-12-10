"""Restore SELECT grants required by the PV designer after dbt deployment."""
import argparse
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg
from psycopg import sql
from scripts.grant_panel_comparison_reader import credentials, READER_ROLE

VIEWS = ("panel_technical_comparison", "inverter_technical_catalog", "pv_single_string_current_screen", "inverter_spec_coverage", "pv_electrical_input_coverage", "inverter_domain_quality")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    admin, reader = credentials()
    if not args.check:
        with psycopg.connect(**admin) as conn:
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA gold TO {}").format(sql.Identifier(READER_ROLE)))
            for view in VIEWS:
                conn.execute(sql.SQL("GRANT SELECT ON gold.{} TO {}").format(
                    sql.Identifier(view), sql.Identifier(READER_ROLE)))
    with psycopg.connect(**reader) as conn:
        assert conn.execute("SHOW transaction_read_only").fetchone() == ("on",)
        for view in VIEWS:
            count = conn.execute(sql.SQL("SELECT count(*) FROM gold.{}").format(sql.Identifier(view))).fetchone()[0]
            print(f"READ PASS: {view}, {count} rows")
    print("PV DESIGNER READER PASS")


if __name__ == "__main__":
    main()

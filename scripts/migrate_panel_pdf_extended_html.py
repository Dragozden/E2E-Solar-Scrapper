"""Extend the existing approval table before building dbt. No source rows changed."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    from scraper.load import get_connection
    with get_connection() as conn:
        conn.execute((ROOT / 'docker/postgres/init/011_panel_pdf_extended_html.sql').read_text(encoding='utf-8'))
    print('EXTENDED HTML ANCHOR MIGRATION PASS')


if __name__ == '__main__':
    main()

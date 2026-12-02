"""Create separate inverter Bronze tables; no changes to panel history."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main():
    from scraper.load import get_connection
    with get_connection() as conn:
        conn.execute((ROOT / 'docker/postgres/init/012_inverter_catalog.sql').read_text(encoding='utf-8'))
    print('INVERTER CATALOG MIGRATION PASS')


if __name__ == '__main__':
    main()

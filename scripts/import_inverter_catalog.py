"""Validate saved catalog report, then optionally append to Bronze in one transaction."""
from pathlib import Path
import argparse
import json
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from scraper.inverter_catalog_bronze import read_report, validate, append_report


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--report',type=Path,required=True)
    p.add_argument('--apply',action='store_true')
    p.add_argument('--allow-partial',action='store_true')
    p.add_argument('--confirm-source-permission',action='store_true')
    p.add_argument('--source-report', type=Path, help='Original collector JSON for a reviewed subset')
    a=p.parse_args(argv)
    if a.apply and not a.confirm_source_permission:
        p.error('Confirm permission to store catalog data')
    try:
        report=read_report(a.report)
        plan,_,_=validate(report, source_path=a.source_report)
        if a.apply:
            if not plan['full_catalog'] and not a.allow_partial:
                raise ValueError('Partial catalog requires --allow-partial')
            from scraper.load import get_connection
            with get_connection() as conn:
                result=append_report(conn,report,allow_partial=a.allow_partial, source_path=a.source_report)
            if result['status']=='INSERTED':
                result['status']='COMMITTED'
        else:
            result={**plan,'status':'PREVIEW_ONLY'}
        print(json.dumps({**result,'database_write':result['status']=='COMMITTED','http_requests_this_import':0},indent=2,ensure_ascii=True))
    except Exception as exc:
        p.exit(1,f'INVERTER IMPORT FAIL: {type(exc).__name__}: {exc}\n')
    return 0


if __name__=='__main__':
    raise SystemExit(main())

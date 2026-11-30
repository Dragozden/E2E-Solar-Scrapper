"""Inspect multiple local PDFs against an exported gap plan. No writes to DB or HTTP."""
from pathlib import Path
import argparse
import json
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from scraper.panel_pdf_batch import batch


def read_json(path):
    with path.open('rb') as fp:
        data=fp.read(1024*1024+1)
    if len(data)>1024*1024:
        raise ValueError('JSON exceeds 1 MiB')
    return json.loads(data.decode('utf-8-sig'))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--pdf-root',type=Path,required=True)
    a=p.parse_args(argv)
    try:
        result=batch(read_json(a.plan),read_json(a.manifest),a.pdf_root)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        print(f'BATCH FAIL: {type(exc).__name__}: {exc}',file=sys.stderr);return 1
    print(json.dumps(result,ensure_ascii=True,indent=2))
    return 0

if __name__=='__main__':
    raise SystemExit(main())

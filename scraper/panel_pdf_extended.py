"""Offline extended PDF field candidates. Never an approval or model match."""
from __future__ import annotations
from decimal import Decimal
import hashlib
import io
from pathlib import Path
import re
import unicodedata

VERSION = 'pdf-extended-preview-v1'
FIELDS = ('temp_coeff_voc_pct_c', 'temp_coeff_pmax_pct_c', 'temp_coeff_isc_pct_c',
          'max_system_voltage_v', 'max_series_fuse_a')
MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 20
LABELS = {
    FIELDS[0]: r'(?:temperature coefficients?(?: of)?|wspolczynnik temperaturowy|wsp temperaturowy)\s+v\s*oc',
    FIELDS[1]: r'(?:temperature coefficients?(?: of)?|wspolczynnik temperaturowy|wsp temperaturowy)\s+p\s*max',
    FIELDS[2]: r'(?:temperature coefficients?(?: of)?|wspolczynnik temperaturowy|wsp temperaturowy)\s+i\s*sc',
    FIELDS[3]: r'(?:max(?:imum)?\.?\s+system voltage|maks(?:ymalne)?\.?\s+napiecie system(?:u|owe))',
    FIELDS[4]: r'(?:max(?:imum)?\.?\s+series fuse rating|maks(?:ymalny)?\.?\s+(?:prad (?:nominalny )?bezpiecznika(?: szeregowego)?|bezpiecznik szeregowy))',
}
NUMBER = r'[+-]?\d+(?:[.,]\d+)?'
TEMP_UNIT = r'%\s*/\s*(?:°\s*c|k)'
# %/K and %/°C describe equal temperature increments, not absolute temperatures.
# Only field-specific, documented notation is accepted in a leading parenthesis.
TEMP_SYMBOL = {FIELDS[0]: r'β\s*[_-]?\s*voc',
               FIELDS[1]: r'γ\s*[_-]?\s*(?:pmp|pmax)',
               FIELDS[2]: r'α\s*[_-]?\s*[il]sc'}
VOLT_NUM = r'(?:\d{1,2}[ ,.]\d{3}|\d{3,4})'
RANGES = {FIELDS[0]: ('-1','0'), FIELDS[1]: ('-1','0'), FIELDS[2]: ('0','0.2'),
          FIELDS[3]: ('500','2000'), FIELDS[4]: ('1','60')}


def normalize(text):
    # NFKC turns masculine ordinal º into a letter o. Normalize only the
    # explicit temperature unit before that conversion.
    text = re.sub(r'%\s*/\s*º\s*[cC]\b', '%/°C', text)
    text = unicodedata.normalize('NFKC', text).replace('−','-').casefold().replace('ł','l')
    text = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', text).strip()


def parse_tail(field, tail):
    tail = tail.strip().lstrip(':').strip()
    if field in FIELDS[:3]:
        tail = re.sub(rf'^\(\s*{TEMP_SYMBOL[field]}\s*\)\s*', '', tail, count=1)
        match = re.fullmatch(rf'({NUMBER})\s*{TEMP_UNIT}', tail)
        if not match:
            match = re.fullmatch(rf'(?:\({TEMP_UNIT}\)|{TEMP_UNIT})\s*[: ]*({NUMBER})', tail)
        if not match:
            return None
        value = Decimal(match.group(1).replace(',','.'))
    elif field == FIELDS[3]:
        # A PDF row may contain the next, unrelated table column. Accept only
        # an explicit certification followed by the complete hail-test grammar;
        # never truncate arbitrary suffixes or ignore a second voltage.
        certificate = r'(?:\(iec(?:\s*/\s*ul)?\)|iec)'
        voltage = rf'(?:dc\s*)?({VOLT_NUM})\s*v\s*(?:dc)?'
        match = re.fullmatch(rf'{voltage}\s*(?:{certificate})?', tail)
        if not match:
            hail = r'hailstone test \d+(?:[.,]\d+)?\s*mm hailstone at the speed of \d+(?:[.,]\d+)?\s*m/s'
            match = re.fullmatch(rf'{voltage}\s*\(iec(?:\s*/\s*ul)?\)\s+{hail}', tail)
        if not match:
            return None
        value = Decimal(re.sub(r'[ ,.]+', '', match.group(1)))
    else:
        match = re.fullmatch(rf'({NUMBER})\s*a', tail)
        if not match:
            return None
        value = Decimal(match.group(1).replace(',','.'))
    low, high = map(Decimal, RANGES[field])
    if not low <= value <= high or (field in FIELDS[:2] and value == 0):
        return None
    return value


def inspect_lines(pages, *, isc_a=None):
    """Each page is (one-based index, text). Multiple/ambiguous rows stay REVIEW."""
    evidence = {f: [] for f in FIELDS}
    for number, text in pages:
        for line in text.splitlines():
            norm = normalize(line)
            for field, pattern in LABELS.items():
                match = re.search(r'(?<!\w)(?:'+pattern+r')(?!\w)', norm)
                if not match:
                    continue
                value = parse_tail(field, norm[match.end():])
                reason = 'EXPLICIT_LABEL_AND_UNIT' if value is not None else 'UNPARSED_OR_AMBIGUOUS_ROW'
                if field == FIELDS[4] and value is not None and isc_a is not None and value < Decimal(str(isc_a)):
                    reason, value = 'FUSE_BELOW_STC_ISC', None
                evidence[field].append({'page': number, 'raw_line': line, 'value': str(value) if value is not None else None,
                                        'reason': reason})
    result = {}
    for field, rows in evidence.items():
        values = {Decimal(r['value']) for r in rows if r['value'] is not None}
        ok = len(values) == 1 and all(r['value'] is not None for r in rows)
        result[field] = {'status': 'CANDIDATE_ONLY' if ok else 'REVIEW_REQUIRED' if rows else 'NO_EVIDENCE',
                         'value': str(next(iter(values))) if ok else None, 'evidence': rows}
    return result


def inspect_pdf(path, *, page=None, isc_a=None):
    path = Path(path)
    with path.open('rb') as fp:
        data = fp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or not data.startswith(b'%PDF-'):
        raise ValueError('Invalid or oversized PDF')

    import pdfplumber

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if not 1 <= len(pdf.pages) <= MAX_PAGES:
            raise ValueError('Page count outside 1..20')
        if page is not None and not 1 <= page <= len(pdf.pages):
            raise ValueError('Requested page outside document')
        pages = [(i, p.extract_text() or '') for i, p in enumerate(pdf.pages, 1) if page is None or i == page]
    return {'policy': VERSION, 'pdf_sha256': hashlib.sha256(data).hexdigest(),
            'pages_examined': [i for i, _ in pages], 'pages_without_text': [i for i, t in pages if not t.strip()],
            'fields': inspect_lines(pages, isc_a=isc_a), 'model_verified': False,
            'database_write': False, 'http_requests': 0}

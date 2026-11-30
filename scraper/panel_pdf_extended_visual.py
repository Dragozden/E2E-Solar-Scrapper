"""Explicit visual corroboration of existing temperature coefficients only.

This never supplies a missing value, repairs a sign, or infers a unit globally.
The current PDF extraction and current Gold values must match the review.
"""
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import re

from scraper.panel_pdf_extended import FIELDS, LABELS, NUMBER, normalize, parse_tail

POLICY = 'extended-existing-unit-review-v1'
MAX_REVIEW_BYTES = 16384
TEMP_FIELDS = frozenset(FIELDS[:3])


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('Duplicate review JSON key')
        obj[key] = value
    return obj


def read_review(path):
    with Path(path).open('rb') as fp:
        raw = fp.read(MAX_REVIEW_BYTES + 1)
    if len(raw) > MAX_REVIEW_BYTES:
        raise ValueError('Oversized visual review')
    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_object)


def corroborate_existing_units(row, report, args, review):
    """Return a new report. Preserve the original raw text and review evidence."""
    identity = dict(policy=POLICY, source_url=args.source_url, pdf_url=args.pdf_url,
                    model=args.model, power_w=args.power, pdf_sha256=args.sha256,
                    page=args.page)
    if (not isinstance(review, dict) or set(review) != set(identity) | {'fields'}
            or any(review[k] != v for k, v in identity.items())
            or report['pdf_sha256'] != args.sha256 or report['pages_examined'] != [args.page]
            or report['pages_without_text'] or type(review['page']) is not int
            or type(review['power_w']) is not int):
        raise ValueError('Visual review identity mismatch')
    fields = review['fields']
    if not isinstance(fields, dict) or not fields or not set(fields) <= TEMP_FIELDS:
        raise ValueError('Only existing temperature fields may be visually corroborated')
    result = deepcopy(report)
    for field, proof in fields.items():
        candidate = report['fields'][field]
        if (row[field] is None or candidate['status'] != 'REVIEW_REQUIRED'
                or candidate['value'] is not None or len(candidate['evidence']) != 1
                or not isinstance(proof, dict) or set(proof) != {'raw_line', 'value', 'unit'}
                or proof['unit'] != '%/°C' or not isinstance(proof['value'], str)
                or not re.fullmatch(NUMBER, proof['value'])):
            raise ValueError('Not eligible for unit-only corroboration: ' + field)
        evidence = candidate['evidence'][0]
        if (evidence['page'] != args.page or evidence['raw_line'] != proof['raw_line']
                or evidence['reason'] != 'UNPARSED_OR_AMBIGUOUS_ROW' or evidence['value'] is not None):
            raise ValueError('Visual review does not match extracted evidence: ' + field)
        # Narrowly allow the demonstrated corrupted glyph, only in a single
        # explicit coefficient row. Other errors and all conflicts fail closed.
        raw = evidence['raw_line']
        if not re.search(r'%\s*/\s*ぎ\s*$', raw):
            raise ValueError('Unsupported or ambiguous unit corruption: ' + field)
        norm = normalize(re.sub(r'%\s*/\s*ぎ\s*$', '%/°C', raw))
        match = re.fullmatch(rf'(?:{LABELS[field]})\s+([+-]?\s*\d+(?:[.,]\d+)?)\s*%/°c', norm)
        if not match:
            raise ValueError('Unsupported or ambiguous unit corruption: ' + field)
        number = re.sub(r'\s+', '', match.group(1))
        value = parse_tail(field, number + '%/°c')
        if (value is None or value != Decimal(proof['value'].replace(',', '.'))
                or value != Decimal(str(row[field]))):
            raise ValueError('Visual review cannot alter the existing numeric value: ' + field)
        result['fields'][field] = dict(status='CANDIDATE_ONLY', value=str(value), evidence=[
            dict(evidence, value=str(value), reason='VISUALLY_CORROBORATED_EXISTING_UNIT',
                 original_reason=evidence['reason'], original_status=candidate['status'],
                 confirmed_unit=proof['unit'])])
    result['existing_unit_review'] = deepcopy(review)
    return result

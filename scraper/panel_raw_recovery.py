"""Conservative, read-only candidates from already saved retailer attributes.

Not a manufacturer approval or a replacement for the production HTML parser.
No network, database or mutation of stored snapshots in this module.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import re
import unicodedata

FIELDS = ("temp_coeff_voc_pct_c", "temp_coeff_pmax_pct_c", "temp_coeff_isc_pct_c",
          "max_system_voltage_v", "max_series_fuse_a", "model")
VERSION = "raw-recovery-v1"


def key(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.casefold().replace("ł", "l"))
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


VOLT_LABELS = {"maksymalne napiecie systemu", "maksymalne napiecie systemowe",
               "maks napiecie systemu", "maks napiecie systemowe", "maximum system voltage", "max system voltage"}
FUSE_LABELS = {"maksymalny prad bezpiecznika", "maks prad bezpiecznika",
               "maksymalny prad bezpiecznika szeregowego", "maks prad bezpiecznika szeregowego",
               "maksymalny bezpiecznik szeregowy", "maks bezpiecznik szeregowy",
               "maximum series fuse rating", "max series fuse rating"}
PROTECTION_LABELS = {"maksymalne zabezpieczenie nadpradowe", "maks zabezpieczenie nadpradowe",
                     "maksymalne zabezpieczenie szeregowe", "maks zabezpieczenie szeregowe"}
MODEL_LABELS = {"model", "model wg karty katalogowej"}
NUM = r"[+-]?\d+(?:[.,]\d+)?"
VOLT = rf"(?:DC\s+)?({NUM})\s*V(?:\s+DC)?(?:\s*\(IEC\)|\s+IEC)?\s*\.?"
AMP = rf"({NUM})\s*A\s*\.?"
TEMP = rf"({NUM})\s*%\s*/\s*[°º]?C\s*\.?"
COMBINED = rf"({NUM})\s*V(?:\s+DC)?\s*[,;]\s*maksymalny\s+prąd\s+bezpiecznika\s*:\s*({NUM})\s*A\s*\.?"


def _match(pattern, value):
    return re.fullmatch(pattern, value.strip().replace("−", "-"), re.IGNORECASE)


def _number(m, i=1):
    return Decimal(m.group(i).replace(",", ".")) if m else None


def recover(rows, missing_fields, *, isc_a=None):
    """Report one item per missing field; conflicting/ambiguous evidence never direct."""
    if not isinstance(rows, list) or any(not isinstance(r, dict) or
            not isinstance(r.get("label"), str) or not isinstance(r.get("value"), str) for r in rows):
        raise ValueError("Expected raw label/value array")
    missing = set(missing_fields)
    if not missing <= set(FIELDS):
        raise ValueError("Unsupported recovery field")
    hits = defaultdict(list)

    def put(field, value, reason, row, review=False):
        if field not in missing:
            return
        if value is None:
            review = True
        if isinstance(value, Decimal):
            low, high = {"max_system_voltage_v": (500, 2000), "max_series_fuse_a": (1, 60),
                         "temp_coeff_voc_pct_c": (-1, 0), "temp_coeff_pmax_pct_c": (-1, 0),
                         "temp_coeff_isc_pct_c": (0, Decimal("0.2"))}[field]
            if not low <= value <= high or (field in (FIELDS[0], FIELDS[1]) and value == 0):
                review, reason = True, "OUT_OF_POLICY_RANGE"
            if field == "max_series_fuse_a" and isc_a is not None and value < Decimal(str(isc_a)):
                review, reason = True, "FUSE_BELOW_STC_ISC"
        hits[field].append({"value": value, "reason": reason, "review": review,
                            "label": row["label"], "raw_value": row["value"]})

    for row in rows:
        k, v = key(row["label"]), row["value"]
        if k in VOLT_LABELS:
            m = _match(COMBINED, v)
            if m:
                put(FIELDS[3], _number(m), "COMBINED_EXPLICIT_VOLTAGE", row)
                put(FIELDS[4], _number(m, 2), "COMBINED_EXPLICIT_FUSE", row)
            else:
                n = _number(_match(VOLT, v))
                put(FIELDS[3], n, "EXPLICIT_VOLTAGE" if n is not None else "AMBIGUOUS_VOLTAGE", row)
        elif k in FUSE_LABELS:
            n = _number(_match(AMP, v))
            put(FIELDS[4], n, "EXPLICIT_FUSE" if n is not None else "AMBIGUOUS_FUSE", row)
        elif k in PROTECTION_LABELS:
            put(FIELDS[4], _number(_match(AMP, v)), "VERIFY_PROTECTION_IS_SERIES_FUSE", row, True)
        elif k in {"maks prad zwrotny", "maksymalny prad zwrotny", "maximum reverse current"}:
            put(FIELDS[4], None, "REVERSE_CURRENT_NOT_FUSE_RATING", row, True)
        elif k in MODEL_LABELS:
            put("model", v.strip() or None, "VERIFY_EXACT_MODEL_VARIANT", row, True)
        else:
            # Accept only complete, explicit coefficient labels, never operating temperatures.
            m = re.fullmatch(r"(?:wsp temperaturowy|wspolczynnik temperaturowy|temperature coefficient(?: of)?) (v ?oc|i ?sc|p ?max)", k)
            if m:
                field = {"voc": FIELDS[0], "pmax": FIELDS[1], "isc": FIELDS[2]}[m.group(1).replace(" ", "")]
                n = _number(_match(TEMP, v))
                put(field, n, "EXPLICIT_TEMPERATURE_COEFFICIENT" if n is not None else "AMBIGUOUS_COEFFICIENT", row)
            elif k in {"wspolczynniki temperaturowe", "temperature coefficients"}:
                # For already recognized grouped values, leave the original parser in charge.
                # A missing coefficient with grouped evidence requires review, not partial guessing.
                for f in FIELDS[:3]:
                    token = {FIELDS[0]: "voc", FIELDS[1]: "pmax", FIELDS[2]: "isc"}[f]
                    if re.search(rf"\b{token}\b", v, re.I):
                        put(f, None, "REVIEW_GROUPED_COEFFICIENT", row, True)

    result = {}
    for f in FIELDS:
        if f not in missing:
            continue
        evidence = hits[f]
        if not evidence:
            result[f] = {"status": "NO_EVIDENCE", "value": None, "evidence": []}
            continue
        values = {h["value"] for h in evidence if h["value"] is not None}
        direct = len(values) == 1 and not any(h["review"] for h in evidence)
        result[f] = {"status": "DIRECT_CANDIDATE" if direct else "REVIEW_REQUIRED",
                     "value": next(iter(values)) if len(values) == 1 else None,
                     "evidence": evidence}
    return result

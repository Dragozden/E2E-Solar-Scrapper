"""Offline scalar extraction retaining each raw row as evidence."""
import re
from decimal import Decimal
from scraper.inverter_catalog import product_url
from scraper.panel_detail_specs import raw_attribute_rows

FIELDS = {
    "Moc znamionowa AC": ("rated_ac_w", "W"),
    "Zalecana maks. moc PV": ("recommended_max_pv_wp", "Wp"),
    "Maks. napięcie wejściowe PV": ("max_pv_voltage_v", "V"),
    "Napięcie startowe": ("start_v", "V"),
    "Maks. prąd wejściowy PV na MPPT": ("max_input_per_mppt_a", "A"),
    "Maks. prąd zwarciowy PV na MPPT": ("max_isc_per_mppt_a", "A"),
}


def parse_inverter_scalars(html, source_url):
    if product_url(source_url) != source_url:
        raise ValueError("Canonical Soltech product URL required")
    rows = raw_attribute_rows(html)
    values, evidence, issues = {}, {}, []
    for label, (field, unit) in FIELDS.items():
        matches = [row for row in rows if row["label"] == label]
        evidence[field] = matches
        if not matches:
            issues.append(field + ":missing")
            continue
        parsed = []
        for row in matches:
            text = row["value"].replace("\u00a0", " ").strip()
            match = re.fullmatch(r"([0-9]{1,3}(?: [0-9]{3})+|[0-9]+)([.,][0-9]+)?\s*" + unit, text)
            if match:
                number = Decimal((match[1] + (match[2] or "")).replace(" ", "").replace(",", "."))
                if number > 0:
                    parsed.append(str(number))
        if len(parsed) != len(matches):
            issues.append(field + ":invalid")
        elif len({Decimal(v) for v in parsed}) != 1:
            issues.append(field + ":conflict")
        else:
            values[field] = parsed[0]
    return {"source_url": source_url, "raw_rows": rows, "values": values,
            "evidence": evidence, "issues": issues, "parser_version": "inverter-scalars-v1"}

"""Offline scalar extraction retaining each raw row as evidence."""
import re
from decimal import Decimal
from urllib.parse import urljoin, urlsplit, urlunsplit
from bs4 import BeautifulSoup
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

    for label, field in (("Zakres napięcia pracy PV", "pv_operating_range_v"),
                         ("Pełny zakres napięcia MPPT przy obciążeniu znamionowym", "full_load_mppt_range_v"),
                         ("Liczba MPPT / maks. liczba wejść", "mppt_and_total_inputs"),
                         ("Liczba MPPT / wejścia na MPPT", "mppt_inputs")):
        aliases = {label}
        if field == "pv_operating_range_v":
            aliases.add("Zakres napięcia MPPT")
        matches = [row for row in rows if row["label"] in aliases]
        evidence[field] = matches
        parsed = []
        for row in matches:
            text = row["value"].replace("\u00a0", " ").strip()
            if field in ("pv_operating_range_v", "full_load_mppt_range_v"):
                match = re.fullmatch(r"([0-9]+(?:[.,][0-9]+)?)\s*[-–]\s*([0-9]+(?:[.,][0-9]+)?)\s*V", text)
                if match:
                    low, high = (Decimal(v.replace(",", ".")) for v in match.groups())
                    if 0 < low < high:
                        parsed.append([str(low), str(high)])
            elif field == "mppt_and_total_inputs":
                match = re.fullmatch(r"([1-9][0-9]?) / ([1-9][0-9]?)", text)
                if match and int(match[2]) >= int(match[1]):
                    parsed.append({"mppt_count":int(match[1]), "total_inputs":int(match[2])})
            else:
                match = re.fullmatch(r"([1-9][0-9]?) / ([1-9](?:\+[1-9])*)", text)
                if match:
                    inputs = [int(n) for n in match[2].split("+")]
                    if int(match[1]) == len(inputs):
                        parsed.append(inputs)
        if not matches:
            issues.append(field + ":missing")
        elif len(parsed) != len(matches):
            issues.append(field + ":invalid")
        elif any(value != parsed[0] for value in parsed):
            issues.append(field + ":conflict")
        else:
            values[field] = parsed[0]

    field = "max_input_by_string_count_a"
    matches = [row for row in rows if row["label"] == "Maks. prąd wejściowy PV na MPPT"]
    conditional = []
    for row in matches:
        match = re.fullmatch(r"([0-9]+) A przy dwóch stringach / ([0-9]+) A przy jednym stringu", row["value"].strip())
        if match and 0 < int(match[2]) <= int(match[1]):
            conditional.append({"1": match[2], "2": match[1]})
    if conditional:
        evidence[field] = matches
        if len(conditional) == len(matches) and all(v == conditional[0] for v in conditional):
            values[field] = conditional[0]
            issues = [i for i in issues if i != "max_input_per_mppt_a:invalid"]
        else:
            issues.append(field + ":conflict")

    documents = {}
    for link in BeautifulSoup(html, "html.parser").select("a[href]"):
        try:
            url = urlsplit(urljoin(source_url, link["href"]))
            if (url.scheme != "https" or not url.hostname or url.username or url.password
                    or url.port not in (None, 443) or not url.path.lower().endswith(".pdf")):
                continue
        except ValueError:
            continue
        description = (link.get_text(" ", strip=True) + " " + url.path).casefold()
        if not any(token in description for token in ("datasheet", "karta", "katal", "certyf", "manual", "instruk", "specification")):
            continue
        target = urlunsplit((url.scheme, url.netloc, url.path, url.query, ""))
        documents.setdefault(target, {"url": target, "label": link.get_text(" ", strip=True)})
    return {"source_url": source_url, "raw_rows": rows, "values": values,
            "evidence": evidence, "issues": issues, "document_links": list(documents.values()), "parser_version": "inverter-scalars-v5"}

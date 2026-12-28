"""Conservative, label-based extraction for domestic electricity statements."""
import re
from datetime import datetime
from decimal import Decimal

CHARGES = {
    "energy": ("Electricity charges", r"cost of electricity|(?:energy|electricity) charges?"),
    "fixed": ("Fixed charges", r"fixed charges?"),
    "fuel": ("Fuel price adjustment", r"fuel price adj(?:ustment)?\.?|fpa"),
    "quarterly": ("Quarterly adjustment", r"quarterly (?:tariff )?adj(?:ustment)?\.?|qtr tariff adj\.?|qta"),
    "duty": ("Electricity duty", r"electricity duty|e\.?d\.?"),
    "tax": ("Combined taxes (omit if itemized)", r"total taxes"),
    "gst": ("General sales tax", r"general sales tax|g\.?s\.?t\.?"),
    "tv": ("TV fee", r"(?:ptv|tv) fee"),
    "arrears": ("Arrears", r"arrears?"),
    "adjustment": ("Bill adjustment", r"bill adj(?:ustment)?\.?"),
    "surcharge": ("Financing surcharge", r"fc surcharge|financing cost surcharge"),
}
MONEY = r"(?:\d{1,3}(?:,\d{3})+|\d{1,10})(?:\.\d{1,2})?"
MONTH = r"(?:[A-Za-z]{3,9}[ /-]+\d{2,4}|\d{4}-\d{2}|\d{2}/\d{4})"
DATE = r"(?:\d{1,2}[ ./-]+[A-Za-z]{3,9}[ ./-]+\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{4})"
LABELS = {
    "billing_month": (r"bill(?:ing)? month", MONTH),
    "reading_date": (r"(?:meter )?reading date", DATE),
    "due_date": (r"due date", DATE),
    "payable_amount": (r"(?:amount )?payable within due date|within due date", MONEY),
}


def calendar_value(raw, month):
    value = re.sub(r"[ ./-]+", "-", raw)
    formats = ("%b-%y", "%b-%Y", "%B-%Y", "%B-%y", "%Y-%m", "%m-%Y") if month else (
        "%d-%b-%Y", "%d-%b-%y", "%d-%B-%Y", "%d-%B-%y", "%Y-%m-%d")
    if not month and re.fullmatch(r"\d{1,2}-\d{1,2}-\d{4}", value):
        if int(value.split("-")[0]) > 12:
            formats = ("%d-%m-%Y",)
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m" if month else "%Y-%m-%d")
        except ValueError:
            pass


def supplement(text, bill, evidence):
    text = re.sub(r"[^\S\n]+", " ", text.replace("?", "-"))
    for key, (label, pattern) in LABELS.items():
        prefix = r"(?:(?:rs\.?|pkr) *)?" if key == "payable_amount" else ""
        matches = re.findall(rf"\b(?:{label}) *[:#=]? *\n? *{prefix}({pattern})(?![\w.,/-])", text, re.I)
        if not matches:
            continue
        values = {float(v.replace(",", "")) if key == "payable_amount"
                  else calendar_value(v, key == "billing_month") for v in matches}
        certain = len(values) == 1 and None not in values
        bill[key] = values.pop() if certain else None
        evidence[key] = {"confidence": "medium" if certain else "uncertain",
                         "reason": "Matched the printed label." if certain else "Conflicting or ambiguous values. Check the document."}

    charges, conflicts = {}, []
    for key, (_, label) in CHARGES.items():
        # Anchor at the start of a line to avoid treating GST on FPA as FPA.
        pattern = rf"^ *(?:{label}) *[:=]? *\n? *(?:rs\.?|pkr)? *(-?{MONEY}|\({MONEY}\)) *(?:/-)? *$"
        values = {v.replace(",", "").replace("(", "-").replace(")", "")
                  for v in re.findall(pattern, text, re.I | re.M)}
        if len({Decimal(v) for v in values}) == 1:
            charges[key] = sorted(values)[0]
        elif values:
            conflicts.append(key)
    if charges:
        bill["charges"] = charges
    if conflicts:
        bill["charge_conflicts"] = conflicts


def submitted_charges(form):
    charges = {}
    for key in CHARGES:
        value = form.get("charge_" + key, "").strip()
        if value:
            if not re.fullmatch(r"-?\d{1,10}(?:\.\d{1,2})?", value):
                raise ValueError("Check the amount for " + CHARGES[key][0] + ". Use up to two decimal places.")
            charges[key] = format(Decimal(value), ".2f")
    if "tax" in charges and ("gst" in charges or "duty" in charges):
        raise ValueError("Use combined taxes or individual taxes to avoid double counting.")
    return charges


def breakdown(bill):
    amounts = {CHARGES[k][0]: Decimal(v) for k, v in bill.get("charges", {}).items() if k in CHARGES}
    total = sum(amounts.values(), Decimal(0))
    payable = bill.get("payable_amount")
    difference = None if payable is None else (Decimal(str(payable)) - total).quantize(Decimal("0.01"))
    scale = max([abs(v) for v in amounts.values()] + [Decimal(1)])
    return {"items_list": [(name, f"{value:,.2f}", int(abs(value)*100/scale), value < 0)
                           for name, value in amounts.items()],
            "total": f"{total:,.2f}", "difference": difference}


# Only accept values directly under recognizable column headings. Isolated
# dates or digits elsewhere on the page are never used to fill missing cells.
HEADINGS = {
    "BILL MONTH": "billing_month", "BILLING MONTH": "billing_month",
    "READING DATE": "reading_date", "DUE DATE": "due_date",
    "PREVIOUS": "previous_reading", "PRESENT": "current_reading",
    "PREVIOUS READING": "previous_reading", "PRESENT READING": "current_reading",
    "CURRENT READING": "current_reading", "UNITS": "reported_units",
    "UNITS CONSUMED": "reported_units", "BILLED UNITS": "reported_units",
    "UNITS BILLED": "reported_units", "PREV": "previous_reading",
    "PREV RDG": "previous_reading", "PRES RDG": "current_reading",
    "TARIFF": "tariff_label",
    "READ DATE": "reading_date",
}


def table_candidates(words):
    rows = []
    for x, y, right, bottom, token in sorted(words, key=lambda w: (w[1], w[0])):
        if not rows or y - rows[-1][0] > (bottom-y)*0.65:
            rows.append((y, []))
        rows[-1][1].append((x, right, bottom-y, token.strip(" :|").upper()))
    for (top, row), (below, values) in zip(rows, rows[1:]):
        row.sort()
        headers = {}
        i = 0
        while i < len(row):
            left, right, height, label = row[i]
            i += 1
            if i < len(row) and label + " " + row[i][3] in HEADINGS:
                label += " " + row[i][3]
                right = row[i][1]
                i += 1
            if label in HEADINGS and below - top <= 5 * height:
                headers[HEADINGS[label]] = (left, right, height)
        if len(headers) < 2:
            continue
        for key, (left, right, height) in headers.items():
            raw = " ".join(token for x, end, _, token in sorted(values)
                           if left-height < (x+end)/2 < right+height and token)
            if key == "tariff_label":
                if re.fullmatch(r"[A-Z]-?\d[A-Z0-9()/.-]{0,14}",raw):
                    yield key,raw
            elif key in LABELS:
                if re.fullmatch(LABELS[key][1], raw):
                    value = calendar_value(raw, key == "billing_month")
                    if value:
                        yield key, value
            elif re.fullmatch(MONEY, raw):
                yield key, float(raw.replace(",", ""))


def apply_tables(bill, evidence, pages, solar):
    candidates = {}
    for words in pages:
        for key, value in table_candidates(words):
            if solar and key in {"reported_units", "previous_reading", "current_reading"}:
                continue
            candidates.setdefault(key, set()).add(value)
    for key, values in candidates.items():
        if evidence.get(key,{}).get("confidence") == "uncertain":
            continue
        if bill[key] is not None:
            values.add(bill[key])
        if len(values) > 1:
            bill[key] = None
            evidence[key] = {"confidence": "uncertain", "reason": "Multiple values found in the table."}
        elif bill[key] is None:
            bill[key] = values.pop()
            evidence[key] = {"confidence": "medium", "reason": "Aligned below a column heading. Verify the row."}

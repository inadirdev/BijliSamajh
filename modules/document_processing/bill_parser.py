"""Layout-specific parser. Owner: Nadir Hussain.

Public contract (frozen):
    parse_bill(file_path) -> {"bill": {...}, "review_required": [...],
                              "errors": [...], "extraction_metadata": {...}}
Never set verified=true here.
"""

import re
from datetime import datetime
import os
from .grid import extract_grid
from .providers import NAMES, canonical, detect, is_solar, layout_text, reconcile, payable_cells
from .statement import supplement, apply_tables
import pymupdf

from modules.document_processing.bill_reader import extract_text
from modules.document_processing.ocr_reader import ocr_image_with_layout, ocr_pdf_with_layout
from modules.document_processing.validation import validate_bill_file

PROVIDER_FORMAT = "unselected_demo_format"
FIELD_PATTERNS = {
    "previous_reading": r"(?:previous|prev(?:ious)?\.?|last|old)\s+(?:meter\s+)?reading\s*[:#-]?\s*([\d,]+(?:\.\d+)?)",
    "current_reading": r"(?:current|present|new)\s+(?:meter\s+)?reading\s*[:#-]?\s*([\d,]+(?:\.\d+)?)",
    "reported_units": r"(?:units\s+(?:consumed|used)|consumption\s+units|total\s+units|energy\s+consumed|units)\s*(?:\(\s*kwh\s*\))?\s*[:#=-]?\s*([\d,]+(?:\.\d+)?)",
    "payable_amount": r"(?:payable\s+amount|net\s+payable|amount\s+payable|total\s+amount\s+due|amount\s+due|bill\s+amount)\s*[:#=-]?\s*(?:rs\.?|pkr)?\s*([\d,]+(?:\.\d{1,2})?)",
    "billing_days": r"(?:billing|bill)\s+days\s*[:#=-]?\s*(\d+)",
}
TARIFF_PATTERN = r"(?:tariff(?:\s+(?:name|category|type))?|consumer\s+category)\s*[:#=-]\s*([^\r\n]{1,80})"
BILL_FIELDS = (
    "provider_format", "billing_month", "reading_date", "due_date",
    "billing_start", "billing_end", "billing_days",
    "previous_reading", "current_reading", "reported_units", "payable_amount",
    "tariff_label", "verified",
)


def _number(value):
    value = value.replace(",", "")
    number = float(value)
    return int(number) if number.is_integer() else number


def _is_lesco_net_metering(text):
    return bool(
        re.search(r"\bLESCO\b", text, re.IGNORECASE)
        and re.search(r"\bNET\s+METERING\b", text, re.IGNORECASE)
    )


def _lesco_payable_amount(page):
    words = page.get("words", [])
    page_height = page.get("height", 0)
    rows = {}
    for word in words:
        key = (word.get("block_num"), word.get("par_num"), word.get("line_num"))
        row = rows.setdefault(key, {"words": [], "left": word["left"], "top": word["top"]})
        row["words"].append(word)
        row["left"] = min(row["left"], word["left"])
        row["top"] = min(row["top"], word["top"])

    row_values = list(rows.values())
    payable_values = set()
    for row in row_values:
        tokens = [word["text"].strip(" :;,.()[]{}").upper() for word in row["words"]]
        if not {"PAYABLE", "WITHIN"}.issubset(tokens):
            continue

        payable_word = next(
            word for word in row["words"]
            if word["text"].strip(" :;,.()[]{}").upper() == "PAYABLE"
        )
        label_left = payable_word["left"]
        label_right = payable_word["left"] + payable_word["width"]
        label_bottom = max(word["top"] + word["height"] for word in row["words"])
        due_rows = []
        for candidate_row in row_values:
            candidate_tokens = {
                word["text"].strip(" :;,.()[]{}").upper()
                for word in candidate_row["words"]
            }
            if not {"DUE", "DATE"}.issubset(candidate_tokens):
                continue
            candidate_words = candidate_row["words"]
            candidate_left = min(word["left"] for word in candidate_words)
            candidate_right = max(word["left"] + word["width"] for word in candidate_words)
            candidate_bottom = max(word["top"] + word["height"] for word in candidate_words)
            if (
                candidate_row is row
                or (
                    label_bottom <= candidate_row["top"] <= label_bottom + 60
                    and candidate_left <= label_right
                    and candidate_right >= label_left
                )
            ):
                due_rows.append((candidate_left, candidate_right, candidate_bottom))
        if not due_rows:
            continue

        due_bottom = max(item[2] for item in due_rows)
        horizontal_margin = max(50, int(page.get("width", 0) * 0.02))
        vertical_limit = max(100, int(page_height * 0.06))
        candidates = set()
        for candidate in words:
            value = candidate["text"].replace(",", "")
            if not re.fullmatch(r"\d+(?:\.\d{1,2})?", value):
                continue
            center_x = candidate["left"] + candidate["width"] / 2
            if (
                due_bottom <= candidate["top"] <= due_bottom + vertical_limit
                and label_left - horizontal_margin <= center_x <= label_right + horizontal_margin
            ):
                try:
                    candidates.add(_number(value))
                except ValueError:
                    continue
        payable_values.update(candidates)

    return next(iter(payable_values)) if len(payable_values) == 1 else None


def _date_order(value):
    match = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", value.strip())
    if not match:
        return None
    first, second = int(match.group(1)), int(match.group(2))
    if first > 12 and second <= 12:
        return "DMY"
    if second > 12 and first <= 12:
        return "MDY"
    return None


def _date(value, order=None):
    value = value.strip()
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError:
        pass
    match = re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", value)
    if not match:
        return None
    first, second, year = (int(part) for part in match.groups())
    order = order or _date_order(value)
    if order == "DMY":
        day, month = first, second
    elif order == "MDY":
        month, day = first, second
    else:
        return None
    try:
        return datetime(year, month, day).date().isoformat()
    except ValueError:
        return None


def _labeled_date_value(text, labels):
    for label in labels:
        match = re.search(rf"{label}\s*[:#-]?\s*(\d{{1,4}}[./-]\d{{1,2}}[./-]\d{{1,4}})", text, re.IGNORECASE)
        if match:
            return match.group(1)
    return None


def _extract_labeled_fields(text):
    bill = {field: None for field in BILL_FIELDS}
    lesco_net_metering = _is_lesco_net_metering(text)
    provider_format = "lesco_net_metering" if lesco_net_metering else PROVIDER_FORMAT
    bill.update({"provider_format": provider_format, "tariff_label": None, "verified": False})
    evidence = {}
    for field, pattern in FIELD_PATTERNS.items():
        if field == "reported_units" and lesco_net_metering:
            pattern = (
                r"(?:units\s+(?:consumed|used)|consumption\s+units|energy\s+consumed)"
                r"\s*(?:\(\s*kwh\s*\))?\s*[:#=-]?\s*([\d,]+(?:\.\d+)?)"
            )
        match = re.search(pattern, text, re.IGNORECASE)
        if field == "reported_units" and match and re.match(r"units\s*\n", match.group(), re.I):
            # PDF table headers can be followed by the first value in a different column.
            match = None
        if match:
            try:
                bill[field] = _number(match.group(1))
            except ValueError:
                continue
            label_text = match.group(0)[:match.start(1)]
            broad_units_label = field == "reported_units" and bool(
                re.fullmatch(r"\s*units\s*(?:\(\s*kwh\s*\))?\s*[:#=-]?\s*", label_text, re.IGNORECASE)
            )
            evidence[field] = {
                "confidence": "medium" if broad_units_label else "high",
                "reason": "Matched an explicit bill label." if not broad_units_label else "Matched a generic units label; verify it is billed consumption.",
            }

    if lesco_net_metering and "reported_units" not in evidence:
        evidence["reported_units"] = {
            "confidence": "uncertain",
            "reason": "Separate import, export, and net-metering registers do not identify one total consumption value.",
        }

    date_labels = {
        "billing_start": (r"billing\s+start(?:\s+date)?", r"period\s+from", r"from\s+date"),
        "billing_end": (r"billing\s+end(?:\s+date)?", r"period\s+to", r"to\s+date"),
    }
    raw_dates = {
        field: _labeled_date_value(text, labels)
        for field, labels in date_labels.items()
    }
    for field, raw_date in raw_dates.items():
        bill[field] = _date(raw_date) if raw_date else None
    inferred_dates = set()
    if raw_dates["billing_start"] and raw_dates["billing_end"]:
        start_order = _date_order(raw_dates["billing_start"])
        end_order = _date_order(raw_dates["billing_end"])
        if bill["billing_start"] is None and end_order:
            bill["billing_start"] = _date(raw_dates["billing_start"], end_order)
            inferred_dates.add("billing_start")
        if bill["billing_end"] is None and start_order:
            bill["billing_end"] = _date(raw_dates["billing_end"], start_order)
            inferred_dates.add("billing_end")

    period_match = None
    if not any(raw_dates.values()):
        date_expression = r"(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[./-]\d{1,2}[./-]\d{4})"
        period_pattern = (
            rf"billing\s+period\s*[:#=-]?\s*({date_expression})"
            rf"\s+(?:to|through)\s+({date_expression})"
        )
        period_match = re.search(period_pattern, text, re.IGNORECASE)
        if period_match:
            period_start, period_end = period_match.groups()
            start_order, end_order = _date_order(period_start), _date_order(period_end)
            bill["billing_start"] = _date(period_start, end_order)
            bill["billing_end"] = _date(period_end, start_order)
            inferred_dates.update(("billing_start", "billing_end"))

    for field in ("billing_start", "billing_end"):
        if bill[field]:
            reason = (
                "Matched a labeled billing period and used its paired unambiguous date format."
                if field in inferred_dates
                else "Matched an explicit billing-period date label."
            )
            evidence[field] = {"confidence": "high", "reason": reason}
        elif raw_dates[field]:
            evidence[field] = {
                "confidence": "uncertain",
                "reason": "A date label was found, but its format is ambiguous or invalid; enter the date from the bill.",
            }

    tariff_match = re.search(TARIFF_PATTERN, text, re.IGNORECASE)
    if tariff_match:
        bill["tariff_label"] = tariff_match.group(1).strip(" .:-")
        evidence["tariff_label"] = {"confidence": "medium", "reason": "Matched a tariff or consumer-category label; verify the text."}

    if bill["billing_start"] and bill["billing_end"]:
        start = datetime.strptime(bill["billing_start"], "%Y-%m-%d").date()
        end = datetime.strptime(bill["billing_end"], "%Y-%m-%d").date()
        if end >= start and bill["billing_days"] is None:
            bill["billing_days"] = (end - start).days + 1
            evidence["billing_days"] = {"confidence": "high", "reason": "Calculated from the explicitly labelled billing-period dates."}

    supplement(text, bill, evidence)
    return bill, evidence


def parse_bill(file_path, provider_hint=None):
    """Extract supported labelled fields while leaving uncertain values for review."""
    validate_bill_file(file_path)
    if provider_hint and provider_hint not in NAMES:
        raise ValueError("Choose a supported provider or automatic detection.")
    is_pdf = os.path.splitext(file_path)[1].lower() == ".pdf"
    notes = []
    try:
        grid = extract_grid(file_path)
    except (RuntimeError, OSError, ValueError):
        grid = None
    if grid:
        values, registers, charges, regions = grid
        name = values.get("provider_name","LESCO")
        solar = name == "LESCO"
        if provider_hint and NAMES[provider_hint] != name:
            raise ValueError("The provider differs from the detected grid. Check the selected company.")
        bill = dict.fromkeys(BILL_FIELDS)
        bill.update(values, provider_format="lesco_net_metering" if solar else "mepco",
                    verified=False, charges=charges)
        evidence = {key: {"confidence": "medium", "reason": f"Read from the {name} grid."}
                    for key in values if key in BILL_FIELDS}
        if solar:
            evidence["reported_units"] = {"confidence": "uncertain",
                "reason": "Separate import and export registers."}
        return {"bill": bill, "errors": [],
                "review_required": [key for key in BILL_FIELDS if bill[key] is None and key != "tariff_label"],
                "extraction_metadata": {"method": "ocr", "provider_format": bill["provider_format"],
                    "regions": regions, "registers": registers, "field_evidence": evidence,
                    "notes": ["LESCO off-peak readings." if solar else "MEPCO printed units checked against both readings."],
                    "confidence_note": "Review the highlighted source cells before saving."}}
    if is_pdf:
        try:
            pages = extract_text(file_path)
            text = "\n".join(pages)
            method = "pdf_text"
        except Exception as error:
            raise ValueError("Could not extract readable text from the PDF.") from error
    else:
        text = ""
        method = "image_ocr"

    native_text = text
    ocr_text = ""
    provider = detect(text) or provider_hint
    bill, evidence = _extract_labeled_fields(canonical(text,provider))
    if is_pdf and not evidence and not text.strip():
        notes.append("Selectable PDF text was insufficient; OCR was attempted.")
    non_whitespace_length = len(re.sub(r"\s", "", text))
    lesco_needs_layout = _is_lesco_net_metering(text)
    should_attempt_ocr = (
        not is_pdf
        or not evidence
        or (provider and (bill["payable_amount"] is None or bill["reported_units"] is None))
        or (len(evidence) < 3 and non_whitespace_length < 120)
        or lesco_needs_layout
    )
    ocr_layout_pages = []
    if should_attempt_ocr:
        try:
            ocr_function = ocr_pdf_with_layout if is_pdf else ocr_image_with_layout
            ocr_layout_pages = ocr_function(file_path)
        except Exception as error:
            notes.append(f"OCR was unavailable or failed ({type(error).__name__}); text extraction remains unverified.")
        else:
            ocr_text = "\n".join(page["text"] for page in ocr_layout_pages)
            ocr_provider = detect(ocr_text)
            if ocr_provider and provider and ocr_provider != provider:
                raise ValueError("The company names disagree. Upload one bill and check the provider selection.")
            provider = ocr_provider or provider
            ocr_bill, ocr_evidence = _extract_labeled_fields(canonical(ocr_text,provider))
            if ocr_text.strip():
                if not evidence and not bill.get("charges") and not lesco_needs_layout:
                    bill, evidence, text = ocr_bill, ocr_evidence, ocr_text
                    method = "ocr"
                else:
                    # Keep native PDF values. Never use a generic register on a solar bill.
                    if _is_lesco_net_metering(ocr_text) or lesco_needs_layout:
                        bill["provider_format"] = "lesco_net_metering"
                        bill["reported_units"] = None
                        evidence["reported_units"] = {"confidence": "uncertain", "reason": "Check separate meter registers."}
                    for field, detail in ocr_evidence.items():
                        if field not in evidence and ocr_bill[field] is not None:
                            bill[field], evidence[field] = ocr_bill[field], detail
                    for key, value in ocr_bill.get("charges", {}).items():
                        if key not in bill.get("charge_conflicts", []):
                            bill.setdefault("charges", {}).setdefault(key, value)
                    notes.append("OCR checked for fields missing from the selectable PDF text.")

    if bill["provider_format"] == "lesco_net_metering":
        bill["payable_amount"] = None
        evidence.pop("payable_amount", None)
        payable_amounts = [
            _lesco_payable_amount(page)
            for page in ocr_layout_pages
        ]
        payable_amounts = [amount for amount in payable_amounts if amount is not None]
        if len(set(payable_amounts)) == 1:
            bill["payable_amount"] = payable_amounts[0]
            evidence["payable_amount"] = {
                "confidence": "medium",
                "reason": "Matched the amount spatially associated with the payable-within-due-date label; verify against the bill.",
            }
        notes.append("Separate net-metering registers were not combined into reported units.")

    layouts = []
    if is_pdf and method == "pdf_text":
        with pymupdf.open(file_path) as document:
            layouts.extend([word[:5] for word in page.get_text("words")] for page in document)
    for page in ocr_layout_pages:
        layouts.append([(w["left"], w["top"], w["left"] + w["width"],
                         w["top"] + w["height"], w["text"]) for w in page.get("words", [])])
    solar = is_solar(native_text + "\n" + ocr_text) or bill["provider_format"] == "lesco_net_metering"
    if provider_hint and provider and provider_hint != provider:
        raise ValueError("The detected provider differs from your selection. Check the file or use automatic detection.")
    if provider:
        bill["provider_name"] = NAMES[provider]
        bill["provider_format"] = provider + ("_net_metering" if solar else "")
        notes.append("Provider selected on upload." if provider_hint else "Provider identified from bill text.")
        for layout in layouts:
            rebuilt = canonical("\n".join(layout_text(layout)), provider)
            candidate, details = _extract_labeled_fields(rebuilt)
            reconcile(bill, evidence, candidate, details)
            if bill["payable_amount"] is None and "payable_amount" not in evidence:
                amounts = set(payable_cells(layout))
                if len(amounts) == 1:
                    bill["payable_amount"] = amounts.pop()
                    evidence["payable_amount"] = {"confidence":"medium","reason":"Aligned below the payment heading."}
    elif solar:
        bill["provider_format"] = "unknown_net_metering"
    if solar:
        for key in ("previous_reading", "current_reading", "reported_units"):
            bill[key] = None
            evidence.pop(key, None)
        evidence["reported_units"] = {"confidence":"uncertain","reason":"Confirm separate solar registers before entering total usage."}
    apply_tables(bill, evidence, layouts, solar)
    if bill.get("charge_conflicts"):
        notes.append("Conflicting charges omitted. Check " + ", ".join(bill["charge_conflicts"]) + ".")
    regions = {}
    if layouts:
        if is_pdf and method == "pdf_text":
            with pymupdf.open(file_path) as doc:
                width, height = doc[0].rect.width, doc[0].rect.height
        else:
            width, height = ocr_layout_pages[0]["width"], ocr_layout_pages[0]["height"]
        targets = {key: bill[key] for key in evidence if bill[key] is not None}
        targets.update({"charge_"+key: v for key, v in bill.get("charges", {}).items()})
        def normalized(token):
            token = str(token).strip(" :").replace(",", "")
            return str(float(token)) if re.fullmatch(r"-?\d+(?:\.\d+)?", token) else token.lower()
        for key, value in targets.items():
            matches = [w for w in layouts[0] if normalized(w[4]) == normalized(value)]
            if len(matches) == 1:
                x, y, r, b, _ = matches[0]
                regions[key] = [round(z*100/size, 3) for z, size in
                                zip((x,y,r,b), (width,height,width,height))]
    review_required = [
        field for field in BILL_FIELDS
        if field not in ("provider_format", "tariff_label", "verified") and bill[field] is None
    ]
    errors = []
    if not text.strip():
        errors.append("No readable bill text was found. Review the PDF or configure Tesseract OCR.")
    elif not bill.get("charges") and not any(bill[field] is not None for field in evidence):
        if bill["provider_format"] == PROVIDER_FORMAT:
            errors.append("No supported labelled fields were recognized; the bill layout has not been selected/configured.")
        else:
            errors.append("No supported fields were recognized in this layout; review the PDF or enter values manually.")

    return {
        "bill": bill,
        "review_required": review_required,
        "errors": errors,
        "extraction_metadata": {
            "method": "pdf_text_and_ocr" if method == "pdf_text" and ocr_text.strip() else method, "regions": regions,
            "provider_format": bill["provider_format"],
            "field_evidence": evidence,
            "confidence_note": "Confidence labels are rule-based indicators of label matching, not calibrated OCR accuracy.",
            "notes": notes + (["Generic labels only; a provider-specific layout is not configured."] if bill["provider_format"] == PROVIDER_FORMAT else []),
        },
    }

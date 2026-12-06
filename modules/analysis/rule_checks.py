"""Explainable deterministic bill alerts."""

import math

UNUSUAL_RATE_THRESHOLD_PERCENT = 20


def warning(code, severity, message, evidence):
    return {"code": code, "severity": severity, "message": message, "evidence": evidence}


def check_bill_warnings(bill, previous_bill=None, units_per_day=None):
    warnings = []
    required = ("billing_days", "previous_reading", "current_reading", "reported_units", "payable_amount")
    for field in required:
        if bill.get(field) is None:
            warnings.append(warning("MISSING_FIELD", "warning", f"{field.replace('_', ' ').capitalize()} was not available; review the bill.", {"field": field}))

    start, end = bill.get("billing_start"), bill.get("billing_end")
    if bill.get("billing_days") is not None and bill["billing_days"] <= 0:
        warnings.append(warning("BILL_PERIOD_INVALID", "warning", "Billing days must be greater than zero.", {"billing_days": bill.get("billing_days")}))
    if start and end and end < start:
        warnings.append(warning("BILL_PERIOD_INVALID", "warning", "Billing end date is before the start date.", {"billing_start": start, "billing_end": end}))

    previous_reading = bill.get("previous_reading")
    current_reading = bill.get("current_reading")
    units = bill.get("reported_units")
    if previous_reading is not None and current_reading is not None and units is not None:
        meter_difference = current_reading - previous_reading
        if meter_difference < 0 or abs(meter_difference - units) > 0.01:
            warnings.append(warning(
                "BILL_READING_MISMATCH", "warning",
                "The difference between the bill's meter readings does not match its reported units; check the values against the bill.",
                {"previous_reading": previous_reading, "current_reading": current_reading, "meter_difference": meter_difference, "reported_units": units},
            ))

    if previous_bill:
        previous_days = previous_bill.get("billing_days")
        previous_units = previous_bill.get("reported_units")
        previous_rate = previous_units / previous_days if previous_units is not None and previous_days and previous_days > 0 else None
        if units_per_day is not None and previous_rate is not None and previous_rate > 0:
            change = ((units_per_day - previous_rate) / previous_rate) * 100
            if abs(change) > UNUSUAL_RATE_THRESHOLD_PERCENT:
                warnings.append(warning(
                    "UNUSUAL_UNIT_RATE", "info",
                    f"Average daily use changed from {previous_rate:.2f} to {units_per_day:.2f} units/day compared with your previous bill.",
                    {"previous_units_per_day": round(previous_rate, 2), "current_units_per_day": round(units_per_day, 2), "change_percent": round(change, 2), "configured_threshold_percent": UNUSUAL_RATE_THRESHOLD_PERCENT},
                ))
        old_amount, amount = previous_bill.get("payable_amount"), bill.get("payable_amount")
        old_units = previous_bill.get("reported_units")
        if old_amount is not None and amount is not None and amount > old_amount and units is not None and old_units is not None and units <= old_units:
            warnings.append(warning(
                "AMOUNT_WITHOUT_UNIT_RISE", "info",
                "The payable amount increased, but reported units did not. Tariff, taxes, arrears or adjustments may contribute.",
                {"previous_amount": old_amount, "current_amount": amount, "previous_units": old_units, "current_units": units},
            ))
    return warnings


def check_meter_warnings(readings):
    warnings = []
    previous = None
    duplicate_dates = set()
    for reading in readings:
        current_date = reading.get("timestamp")
        current = reading.get("cumulative_reading")
        if current is None or not isinstance(current, (int, float)) or not math.isfinite(current) or current < 0:
            warnings.append(warning("INVALID_METER_READING", "warning", "Meter reading must be a non-negative number.", {"reading": reading}))
        if previous and current_date == previous.get("timestamp") and current_date not in duplicate_dates:
            duplicate_dates.add(current_date)
            warnings.append(warning(
                "DUPLICATE_METER_DATE",
                "warning",
                "More than one reading has the same date; intervals touching that date cannot be verified.",
                {
                    "timestamp": current_date,
                    "readings": [previous.get("cumulative_reading"), current],
                },
            ))
        if (
            previous
            and current_date != previous.get("timestamp")
            and current is not None
            and previous.get("cumulative_reading") is not None
            and current < previous["cumulative_reading"]
        ):
            warnings.append(warning(
                "READING_INCONSISTENCY",
                "warning",
                "The later cumulative meter reading is lower than the earlier reading; check both dates and values.",
                {
                    "previous_timestamp": previous.get("timestamp"),
                    "previous": previous["cumulative_reading"],
                    "timestamp": current_date,
                    "current": current,
                },
            ))
        previous = reading
    return warnings

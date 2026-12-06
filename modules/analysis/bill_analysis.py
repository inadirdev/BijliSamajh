"""Owner: Ayesha Khan. Public contract (frozen):
    analyze_bill(verified_bill, previous_bills) -> {units_per_day,
        unit_change_percent, amount_change, reading_consistency, warnings}
"""

from modules.analysis.rule_checks import check_bill_warnings

def analyze_bill(verified_bill, previous_bills):
    if not verified_bill or verified_bill.get("verified") is not True:
        raise ValueError("Bill analysis requires a verified bill record.")

    units = verified_bill.get("reported_units")
    days = verified_bill.get("billing_days")
    units_per_day = units / days if units is not None and days is not None and days > 0 else None
    previous = next((bill for bill in reversed(previous_bills or []) if bill.get("verified") is True), None)
    previous_units = previous.get("reported_units") if previous else None
    previous_amount = previous.get("payable_amount") if previous else None
    unit_change = None
    if units is not None and previous_units is not None and previous_units > 0:
        unit_change = ((units - previous_units) / previous_units) * 100
    amount = verified_bill.get("payable_amount")
    amount_change = amount - previous_amount if amount is not None and previous_amount is not None else None

    previous_reading = verified_bill.get("previous_reading")
    current_reading = verified_bill.get("current_reading")
    reading_consistency = {
        "consistent": None,
        "meter_difference": current_reading - previous_reading if current_reading is not None and previous_reading is not None else None,
        "reported_units": units,
    }
    difference = reading_consistency["meter_difference"]
    if difference is not None and units is not None:
        reading_consistency["consistent"] = abs(difference - units) <= 0.01

    return {
        "units_per_day": round(units_per_day, 2) if units_per_day is not None else None,
        "unit_change_percent": round(unit_change, 2) if unit_change is not None else None,
        "amount_change": round(amount_change, 2) if amount_change is not None else None,
        "reading_consistency": reading_consistency,
        "warnings": check_bill_warnings(verified_bill, previous, units_per_day),
    }

"""Compare verified bills without hiding billing-period differences."""


def compare_bills(bills):
    result = []
    for bill in sorted((item for item in bills if item.get("verified") is True), key=lambda item: item.get("billing_end") or ""):
        days = bill.get("billing_days")
        units = bill.get("reported_units")
        result.append({
            **bill,
            "units_per_day": round(units / days, 2) if units is not None and days is not None and days > 0 else None,
        })
    return result

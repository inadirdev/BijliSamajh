"""Dashboard calculations use only the current account's confirmed records."""
from datetime import date
from modules.document_processing.statement import CHARGES, breakdown


def month(bill):
    return (bill.get("billing_month") or bill.get("billing_end") or bill.get("reading_date") or "")[:7]


def daily(bill):
    units, days = bill.get("reported_units"), bill.get("billing_days")
    if units is not None and days and days > 0:
        return units / days


def imports(bill):
    values = bill.get("registers", {})
    if all(k in values for k in ("offpeak", "peak")):
        return round(values["offpeak"] + values["peak"], 3)


def dashboard(records, selected=None):
    bills = sorted(records, key=lambda b: (month(b), b["id"]))
    if not bills:
        return {"bills": [], "latest": None}
    bill = next((b for b in bills if b["id"] == selected), bills[-1])
    periods = {month(b): b for b in bills if month(b) and month(b) < month(bill)}
    previous = list(periods.values())[-1] if periods else None
    if month(bill):
        periods[month(bill)] = bill
    rows = [{"label": key, "units": b.get("reported_units"), "amount": b.get("payable_amount"),
             "daily": round(daily(b), 2) if daily(b) is not None else None, "imports": imports(b)}
            for key, b in periods.items()]
    charges = breakdown(bill)
    lines = [{"label": CHARGES[k][0], "amount": float(v)} for k, v in bill.get("charges", {}).items()
             if k in CHARGES]
    tips = []
    delta = None
    rate = daily(bill)
    if previous and rate is not None and daily(previous) and previous.get("provider_format") == bill.get("provider_format"):
        start = date.fromisoformat(month(previous) + "-01")
        end = date.fromisoformat(month(bill) + "-01")
        if 28 <= (end-start).days <= 31:
            change = rate / daily(previous) - 1
            delta = f"{change:+.1%} vs {month(previous)}"
            if change > .10:
                tips.append(f"Daily use rose by {rate-daily(previous):.2f} kWh. Check changes in appliance schedules and compare readings at the same time each day.")
            elif change < -.10:
                tips.append(f"Daily use fell by {daily(previous)-rate:.2f} kWh. Check which routine changes you can maintain next month.")
    total = imports(bill)
    if total:
        tips.append(f"Peak hours accounted for {bill['registers']['peak']/total:.0%} of grid imports. Check your tariff and peak times before shifting flexible loads.")
    if lines and charges["difference"] not in (None, 0):
        tips.append(f"The payable amount minus recorded charges is Rs. {charges['difference']:,.2f}. Check credits, arrears and unrecorded items.")
    if not lines:
        tips.append("Confirm individual charge lines on your next upload to see how much went to energy, taxes and adjustments.")
    if rate is None and total is None:
        tips.append("Check the original for billed units and billing days. Both are needed for a daily average.")
    elif rate is not None and delta is None:
        tips.append("Add a comparable bill from the preceding month to measure the change in daily use.")
    if lines and not tips and rate is None:
        tips.append("Check your peak and off-peak readings again next cycle to track changes in grid use.")
    if not tips:
        tips.append(f"Use {rate:.2f} kWh/day as a reference when checking your next meter readings.")
    return dict(bills=bills, latest=bill, period=month(bill), rate=rate, delta=delta, tips=tips,
                grid_total=total, solar=bill.get("registers", {}), charges=charges,
                chart={"rows": rows, "lines": lines})
